
from django.db import models

class ChatMessage(models.Model):
    session_id = models.CharField(max_length=100)
    sender = models.CharField(max_length=50)  # 'user' or 'assistant'
    content = models.TextField()
    cypher_query = models.TextField(blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['timestamp']

class UploadedFile(models.Model):
    filename = models.CharField(max_length=255)
    upload_date = models.DateTimeField(auto_now_add=True)
    file_path = models.CharField(max_length=500, blank=True, null=True)
    processing_status = models.CharField(max_length=50, default='processing')  # processing, completed, failed
    node_count = models.IntegerField(default=0)
    edge_count = models.IntegerField(default=0)
    file_id = models.CharField(max_length=100, unique=True)  # UUID for Neo4j tagging

    class Meta:
        ordering = ['-upload_date']

    def __str__(self):
        return f"{self.filename} ({self.processing_status})"
