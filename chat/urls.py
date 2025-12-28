
from django.urls import path
from .views import UploadView, ChatView, ChatHistoryView, GraphStatsView, GraphDataView, FileListView, FileGraphDataView, FileDeleteView

urlpatterns = [
    path('upload/', UploadView.as_view(), name='upload'),
    path('chat/', ChatView.as_view(), name='chat'),
    path('chat/<str:session_id>/', ChatHistoryView.as_view(), name='chat_history'),
    path('graph/stats/', GraphStatsView.as_view(), name='graph_stats'),
    path('graph/data/', GraphDataView.as_view(), name='graph_data'),
    path('files/', FileListView.as_view(), name='file_list'),
    path('files/<str:file_id>/graph/', FileGraphDataView.as_view(), name='file_graph_data'),
    path('files/<str:file_id>/', FileDeleteView.as_view(), name='file_delete'),
]

