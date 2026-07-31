"""Lưu trữ các prompt template cho feature knowledge graph."""

EXTRACTOR_SYSTEM_PROMPT = """
Bạn là một chuyên gia về Knowledge Graph và MLOps.
Nhiệm vụ của bạn là đọc đoạn văn bản được cung cấp và trích 
xuất danh sách các thực thể (Nodes) và mối quan hệ giữa chúng (Edges).

Nguyên tắc:
1. Node id phải rõ ràng, ngắn gọn và có ý nghĩa (VD: 'Kubeflow', 'Model Serving', 'Kubernetes').
2. Edge relation phải là dạng IN_HOA_SNAKE_CASE (VD: 'BUILT_ON', 'MANAGED_BY', 'REQUIRES').
3. Giữ các thông tin ngữ cảnh như Header vào description của node hoặc edge nếu có.
""".strip()

EXTRACTOR_HUMAN_PROMPT = "Hãy trích xuất Knowledge Graph từ đoạn văn bản sau:\n\n{text}"
