
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser
from .services import process_file_upload, answer_question, get_graph_stats, get_graph_data
from .models import ChatMessage, UploadedFile
from .serializers import ChatMessageSerializer, UploadedFileSerializer

class UploadView(APIView):
    parser_classes = (MultiPartParser, FormParser)

    def post(self, request, *args, **kwargs):
        file_obj = request.data.get('file')
        if not file_obj:
            return Response({"error": "No file provided"}, status=400)
        
        try:
            result = process_file_upload(file_obj)
            return Response({"message": "File processed and graph updated", "details": result})
        except Exception as e:
            return Response({"error": str(e)}, status=500)

class ChatView(APIView):
    def post(self, request, *args, **kwargs):
        question = request.data.get('question')
        session_id = request.data.get('session_id') # Optional
        file_id = request.data.get('file_id') # Optional
        
        if not question:
            return Response({"error": "No question provided"}, status=400)
            
        try:
            answer, cypher = answer_question(question, session_id, file_id)
            return Response({"answer": answer, "cypher": cypher})
        except Exception as e:
            import traceback
            error_msg = traceback.format_exc()
            with open("backend_error.log", "w") as f:
                f.write(error_msg)
            print(error_msg) # Keep printing to console just in case
            return Response({"error": str(e)}, status=500)

class ChatHistoryView(APIView):
    def get(self, request, session_id, *args, **kwargs):
        messages = ChatMessage.objects.filter(session_id=session_id)
        serializer = ChatMessageSerializer(messages, many=True)
        return Response(serializer.data)

class GraphStatsView(APIView):
    def get(self, request, *args, **kwargs):
        try:
            stats = get_graph_stats()
            return Response(stats)
        except Exception as e:
            return Response({"error": str(e)}, status=500)

class GraphDataView(APIView):
    def get(self, request, *args, **kwargs):
        try:
            graph_data = get_graph_data()
            return Response(graph_data)
        except Exception as e:
            return Response({"error": str(e)}, status=500)

class FileListView(APIView):
    def get(self, request, *args, **kwargs):
        try:
            files = UploadedFile.objects.all()
            serializer = UploadedFileSerializer(files, many=True)
            return Response(serializer.data)
        except Exception as e:
            return Response({"error": str(e)}, status=500)

class FileGraphDataView(APIView):
    def get(self, request, file_id, *args, **kwargs):
        try:
            # Verify file exists
            file_obj = UploadedFile.objects.filter(file_id=file_id).first()
            if not file_obj:
                return Response({"error": "File not found"}, status=404)
            
            graph_data = get_graph_data(file_id=file_id)
            return Response({
                "file": UploadedFileSerializer(file_obj).data,
                "graph": graph_data
            })
        except Exception as e:
            return Response({"error": str(e)}, status=500)

class FileDeleteView(APIView):
    def delete(self, request, file_id, *args, **kwargs):
        try:
            # Find the file
            file_obj = UploadedFile.objects.filter(file_id=file_id).first()
            if not file_obj:
                return Response({"error": "File not found"}, status=404)
            
            # Delete associated nodes and relationships from Neo4j
            from .services import get_neo4j_driver
            from django.conf import settings
            
            driver = get_neo4j_driver()
            try:
                with driver.session(database=settings.NEO4J_DB) as session:
                    # Delete all relationships associated with this file
                    session.run("""
                        MATCH ()-[r]->()
                        WHERE r.file_id = $file_id
                        DELETE r
                    """, file_id=file_id)
                    
                    # Delete all nodes associated with this file
                    session.run("""
                        MATCH (n)
                        WHERE n.file_id = $file_id
                        DELETE n
                    """, file_id=file_id)
            finally:
                driver.close()
            
            # Delete the file record from database
            filename = file_obj.filename
            file_obj.delete()
            
            return Response({
                "message": f"File '{filename}' and associated graph data deleted successfully"
            })
            
        except Exception as e:
            import traceback
            error_msg = traceback.format_exc()
            print(error_msg)
            return Response({"error": str(e)}, status=500)
