from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    path('site/', views.PublicSiteSettings.as_view(), name='public-site'),
    path('cities/', views.CityListView.as_view(), name='city_list'),
    path('popular-routes/', views.PopularRouteListView.as_view(), name='popular_routes'),
]