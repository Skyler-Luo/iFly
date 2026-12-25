"""按已维护的班次信息展示机场，同一城市可能有多个机场和航站楼。"""


def get_airport_info(flight, side):
    return {
        'city': getattr(flight, f'{side}_city'),
        'name': getattr(flight, f'{side}_airport'),
        'code': getattr(flight, f'{side}_airport_code'),
        'terminal': getattr(flight, f'{side}_terminal'),
    }


def airport_label(flight, side):
    info = get_airport_info(flight, side)
    return ' '.join(filter(None, [info['name'] or info['code'], info['terminal']]))


def boarding_airports(flight):
    result = {}
    for side in ('departure', 'arrival'):
        result[side + '_airport'] = airport_label(flight, side)
        result[side + '_city_code'] = getattr(flight, side + '_airport_code')
    return result
