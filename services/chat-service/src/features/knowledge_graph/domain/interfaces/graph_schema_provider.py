"""Interface chuẩn cho việc lấy schema đồ thị."""
import abc


class IGraphSchemaProvider(abc.ABC):
    """Cung cấp schema đồ thị để đưa vào prompt sinh câu truy vấn."""

    @abc.abstractmethod
    async def get_schema(self) -> str:
        """Lấy schema đồ thị hiện tại.

        Returns:
            str: Mô tả schema dạng văn bản, sẵn sàng nhét vào prompt.
        """
        ...
