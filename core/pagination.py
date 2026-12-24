from rest_framework.pagination import PageNumberPagination


class ClientPageNumberPagination(PageNumberPagination):
    """保留默认分页大小，支持订单、航班和通知列表指定每页条数。"""

    page_size_query_param = 'page_size'
    max_page_size = 100
