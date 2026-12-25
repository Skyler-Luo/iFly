"""排班 CSV 与单条航班编辑共用校验及库存规则。"""
import csv
import io
from datetime import datetime

from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers

from .models import Flight
from .serializers import FlightSerializer

REQUIRED = (
    'flight_number', 'departure_city', 'arrival_city', 'departure_time', 'arrival_time',
    'price', 'capacity', 'aircraft_type',
)
FIELDS = REQUIRED + (
    'airline_name', 'discount', 'seats_per_row', 'baggage_allowance', 'is_international',
    'direct_flight', 'meal_service', 'wifi', 'entertainment', 'power_outlet', 'gate', 'status',
    'departure_airport', 'arrival_airport', 'departure_airport_code', 'arrival_airport_code',
    'departure_terminal', 'arrival_terminal', 'boarding_time',
    'actual_departure_time', 'actual_arrival_time', 'available_seats',
)


def csv_value(value):
    if isinstance(value, datetime):
        return timezone.localtime(value).isoformat()
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def export_schedule(queryset):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="flights.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(FIELDS)
    for row in queryset.values_list(*FIELDS).iterator(chunk_size=500):
        writer.writerow([csv_value(value) for value in row])
    return response


def row_error(line, message):
    raise serializers.ValidationError({'detail': f'CSV 第 {line} 行，{message}。未写入任何航班'})


def error_message(errors):
    if isinstance(errors, dict):
        return '，'.join(f'{key} {error_message(value)}' for key, value in errors.items())
    if isinstance(errors, list):
        return '，'.join(map(str, errors))
    return str(errors)


@transaction.atomic
def import_schedule(upload, preview, context):
    if not upload:
        raise serializers.ValidationError({'detail': '请选择 UTF-8 编码的 CSV 文件'})
    created = updated = unchanged = 0
    seen = set()
    line = 1
    try:
        with io.TextIOWrapper(upload.file, encoding='utf-8-sig', newline='') as source:
            reader = csv.DictReader(source, strict=True)
            columns = [key.strip() for key in reader.fieldnames or []]
            if len(columns) != len(set(columns)):
                row_error(line, '列名重复')
            if missing := set(REQUIRED) - set(columns):
                row_error(line, '缺少列 ' + '、'.join(sorted(missing)))
            if unknown := set(columns) - set(FIELDS):
                row_error(line, '未知列 ' + '、'.join(sorted(unknown)))
            reader.fieldnames = columns
            for raw in reader:
                line = reader.line_num
                if None in raw or None in raw.values():
                    row_error(line, '列数与表头不匹配')
                row = {k: v.strip() for k, v in raw.items() if v.strip()}
                if not row:
                    continue
                if missing := set(REQUIRED) - row.keys():
                    row_error(line, '缺少 ' + '、'.join(sorted(missing)))
                row['flight_number'] = row['flight_number'].upper()
                try:
                    stamp = serializers.DateTimeField().run_validation(row['departure_time'])
                except serializers.ValidationError:
                    row_error(line, '计划起飞时间格式不正确')
                key = (row['flight_number'], stamp)
                if key in seen:
                    row_error(line, '文件内重复出现同一班次')
                seen.add(key)
                current = Flight.objects.select_for_update().filter(
                    flight_number=key[0], departure_time=stamp
                ).first()
                serializer = FlightSerializer(current, data=row, partial=current is not None, context=context)
                if not serializer.is_valid():
                    row_error(line, error_message(serializer.errors))
                if current is None:
                    created += 1
                elif all(getattr(current, k) == v for k, v in serializer.validated_data.items()):
                    unchanged += 1
                    continue
                else:
                    updated += 1
                if not preview:
                    serializer.save()
    except UnicodeDecodeError:
        row_error(line, '无法解码，请将文件另存为 UTF-8 CSV')
    except csv.Error:
        row_error(line, 'CSV 格式错误，请检查引号和分隔符')
    except IntegrityError:
        row_error(line, '班次信息已变化，请重新预览')
    if not seen:
        row_error(line, '没有可导入的航班')
    return {'created': created, 'updated': updated, 'unchanged': unchanged, 'preview': preview}
