"""Gọi HTTP API của ingest-service để nạp một file tài liệu.

Cách dùng (ingest-service phải đang chạy):
    uv run python -m scripts.ingest_doc <đường_dẫn_file.md>
"""
import asyncio
import httpx
import sys

API_URL = "http://localhost:8000/api/kg"

async def ingest_doc(file_path: str):
    print(f"Đang phân tích và nạp tài liệu: {file_path} vào Knowledge Graph...")
    async with httpx.AsyncClient(timeout=300.0) as client:
        try:
            response = await client.post(f"{API_URL}/ingest", json={"source_path": file_path})
            response.raise_for_status()
            data = response.json()
            print("Nạp thành công!")
            print(f"- Số Nodes trích xuất: {data.get('nodes_count')}")
            print(f"- Số Edges trích xuất: {data.get('edges_count')}")
            print(f"- Số chunk lỗi: {data.get('failed_chunks')}")
            print(f"- Trạng thái: {data.get('status')}")
        except Exception as e:
            print(f"Lỗi khi nạp tài liệu: {e}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Sử dụng: python -m scripts.ingest_doc <đường_dẫn_file.md>")
        sys.exit(1)
    asyncio.run(ingest_doc(sys.argv[1]))
