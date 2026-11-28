from django.core.paginator import Paginator
from django.db.models import Subquery
from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


class MatchWindowPaginator(Paginator):
    def page(self, number):
        number = self.validate_number(number)
        bottom = (number - 1) * self.per_page
        top = min(bottom + self.per_page, self.count)
        # Limit the narrow ID scan before loading wide match/team rows. One SQL statement
        # keeps the window and rows in the same snapshot, including during result edits.
        identifiers = self.object_list.select_related(None).values("pk")[bottom:top]
        rows = self.object_list.filter(pk__in=Subquery(identifiers))
        return self._get_page(rows, number, self)


class MatchPagination(StandardPagination):
    django_paginator_class = MatchWindowPaginator
