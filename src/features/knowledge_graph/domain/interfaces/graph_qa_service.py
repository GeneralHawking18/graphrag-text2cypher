"""Interface chuẩn cho dịch vụ hỏi đáp đồ thị (Graph QA Service)."""
import abc

class IGraphQAService(abc.ABC):
    """Quy định chuẩn giao tiếp với dịch vụ QA trên Knowledge Graph."""

    @abc.abstractmethod
    async def ask_question(self, question: str) -> str:
        """Thực hiện truy vấn hỏi đáp với Knowledge Graph.
        
        Args:
            question (str): Câu hỏi tự nhiên từ người dùng.
            
        Returns:
            str: Câu trả lời.
            
        Raises:
            GraphQueryError: Nếu không thể kết nối hoặc truy vấn bị lỗi.
        """
        ...
