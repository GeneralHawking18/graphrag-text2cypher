"""Lưu trữ các prompt template cho feature knowledge graph."""

EXTRACTOR_SYSTEM_PROMPT = """
Bạn là một chuyên gia về Knowledge Graph và MLOps.
Nhiệm vụ của bạn là đọc đoạn văn bản được cung cấp và trích 
xuất danh sách các thực thể (Nodes) và mối quan hệ giữa chúng (Edges).

Nguyên tắc:
1. Node id là DANH TÍNH của thực thể trong đồ thị: hai node có id khác nhau một ký tự sẽ
   thành hai thực thể riêng biệt. Vì vậy id phải được chuẩn hoá, không phải copy thô:
   - Viết hoa chữ đầu mỗi từ (Title Case), kể cả khi văn bản viết thường:
     "model serving" -> "Model Serving".
   - Nếu văn bản có cả dạng đầy đủ và dạng viết tắt, dùng DẠNG VIẾT TẮT:
     "Machine Learning Operations (MLOps)" -> "MLOps".
   - Giữ nguyên cách viết hoa riêng của tên sản phẩm: "PyTorch", "KServe", "Scikit-Learn".
   - Không thêm và không bớt chữ so với tên gọi thực thể: hệ sinh thái Ray là
     "Ray Ecosystem", không phải "Ray".
2. Node type phải chọn từ danh sách sau, không tự tạo loại mới nếu còn loại phù hợp:
   Technology, Framework, Library, Platform, Tool, Concept, Process,
   Organization, Person, Dataset, Model, Metric, Ecosystem.
   Khi một thực thể có thể xếp vào nhiều loại, chọn loại CỤ THỂ NHẤT và giữ nguyên
   loại đó cho thực thể ấy ở mọi chỗ. Ví dụ: nếu văn bản gọi PyTorch, TensorFlow và
   Scikit-Learn cùng là "Python library" thì cả ba đều là Library, không được cái này
   Library cái kia Framework.
3. Edge relation phải là dạng IN_HOA_SNAKE_CASE (VD: 'BUILT_ON', 'MANAGED_BY', 'REQUIRES').
4. Mọi source_id và target_id của edge PHẢI có mặt trong danh sách nodes. Edge trỏ tới
   một id không khai báo sẽ bị bỏ đi lúc lưu, tức thông tin mất mà không báo lỗi.
5. Giữ các thông tin ngữ cảnh như Header vào description của node hoặc edge nếu có.
""".strip()

EXTRACTOR_HUMAN_PROMPT = "Hãy trích xuất Knowledge Graph từ đoạn văn bản sau:\n\n{text}"
