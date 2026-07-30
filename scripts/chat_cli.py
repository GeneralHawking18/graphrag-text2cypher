import asyncio
import httpx

API_URL = "http://localhost:8000/api/kg"

async def chat():
    print("=======================================")
    print("🤖 Chatbot Knowledge Graph đã sẵn sàng!")
    print("Gõ 'quit' hoặc 'exit' để thoát.")
    print("=======================================\n")
    
    async with httpx.AsyncClient(timeout=120.0) as client:
        while True:
            try:
                question = input("Bạn: ")
                if question.strip().lower() in ['quit', 'exit']:
                    print("Tạm biệt!")
                    break
                if not question.strip():
                    continue

                response = await client.post(f"{API_URL}/chat", json={"question": question})
                response.raise_for_status()
                data = response.json()
                
                print(f"\nBot: {data.get('answer')}\n")
                
            except httpx.HTTPError as e:
                print(f"\n[Lỗi kết nối API]: {e}\n")
            except Exception as e:
                print(f"\n[Lỗi]: {e}\n")

if __name__ == "__main__":
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        print("\nTạm biệt!")
