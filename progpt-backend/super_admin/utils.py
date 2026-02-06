from django.db.models import Q
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({'count': self.page.paginator.count, 'total_pages': self.page.paginator.num_pages, 'next': self.get_next_link(), 'previous': self.get_previous_link(), 'results': data})


def apply_filters_and_pagination(model_or_queryset, request, search_fields=None, filter_fields=None, ordering_fields=None, default_ordering='-id'):
    """
    Apply filtering, sorting, and pagination to any model queryset

    Args:
        model_or_queryset: Django model class or pre-built queryset
        request: HTTP request object
        search_fields: List of fields to search in (for 'search' parameter)
        filter_fields: Dict of field mappings for filtering
        ordering_fields: List of allowed ordering fields
        default_ordering: Default ordering field

    Returns:
        Paginated response data and paginator
    """
    if hasattr(model_or_queryset, '_meta'):
        queryset = model_or_queryset.objects.all()
    else:
        queryset = model_or_queryset

    # Apply search filtering
    search = request.query_params.get('search')
    if search and search_fields:
        search_q = Q()
        for field in search_fields:
            search_q |= Q(**{f"{field}__icontains": search})
        queryset = queryset.filter(search_q)

    # Apply field filtering
    if filter_fields:
        for param, field in filter_fields.items():
            value = request.query_params.get(param)
            if value is not None:
                if isinstance(value, str) and value.lower() in ['true', 'false']:
                    value = value.lower() == 'true'
                queryset = queryset.filter(**{field: value})

    # Apply sorting
    ordering = request.query_params.get('ordering', default_ordering)
    if ordering_fields and ordering.lstrip('-') in ordering_fields:
        queryset = queryset.order_by(ordering)
    elif not ordering_fields:
        queryset = queryset.order_by(ordering)

    # Apply pagination
    paginator = StandardPagination()
    page = paginator.paginate_queryset(queryset, request)

    return page, paginator
