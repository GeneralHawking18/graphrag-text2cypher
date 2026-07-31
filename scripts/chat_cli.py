import asyncio
import json
import uuid
import httpx

API_URL = "http://localhost:8000/api/kg"


async def chat():
    thread_id = str(uuid.uuid4())
    print("=======================================")
    print("🤖 Chatbot Knowledge Graph đã sẵn sàng!")
    print(f"Thread ID: {thread_id}")
    print("Gõ 'quit' hoặc 'exit' để thoát.")
    print("=======================================\n")

    async with httpx.AsyncClient(timeout=120.0) as client:
        while True:
            try:
                question = input("Bạn: ")
                if question.strip().lower() in ["quit", "exit"]:
                    print("Tạm biệt!")
                    break
                if not question.strip():
                    continue

                print("Bot: ", end="", flush=True)
                async with client.stream(
                    "POST", f"{API_URL}/chat", json={"thread_id": thread_id, "question": question}
                ) as response:
                    async for line in response.aiter_lines():
                        if not line.startswith("data: "):
                            continue
                        event = json.loads(line[len("data: "):])
                        if event["type"] == "token":
                            print(event["content"], end="", flush=True)
                        elif event["type"] == "citation":
                            print(f"\n[Cypher]: {event['cypher_query']}")
                        elif event["type"] == "error":
                            print(f"\n[Lỗi]: {event['message']}")
                print("\n")

            except httpx.HTTPError as e:
                print(f"\n[Lỗi kết nối API]: {e}\n")
            except Exception as e:
                print(f"\n[Lỗi]: {e}\n")


if __name__ == "__main__":
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        print("\nTạm biệt!")
