"""Kiểm quote của bộ đề là trích dẫn nguyên văn của đúng file nó khai.

Vì sao tồn tại: đề v2 do máy soạn và TỰ CHỐT, không qua duyệt tay (quyết định
2026-08-19). Đáp án sai trong một bộ đề đóng băng làm mọi hệ đo trên nó lệch
theo, và luật N4 cấm sửa sau khi thấy điểm. Validator này chứng minh được một
nửa: BẰNG CHỨNG TỒN TẠI ĐÚNG CHỖ KHAI. Nửa còn lại (câu hỏi có hay không) không
máy nào chứng minh nổi — rủi ro còn lại của việc bỏ duyệt tay.

Chỉ chạy được ở máy có corpus (đọc qua CORPUS_PATH) — chấp nhận, vì soạn đề vốn
cần corpus.
"""
import re
import unicodedata
from pathlib import Path
from typing import Any


def norm_text(s: str) -> str:
    """NFC -> hạ chữ thường -> gộp khoảng trắng. NFC đứng trước và không được bỏ:
    chữ `ế` dạng tổ hợp và dạng dựng sẵn nhìn giống hệt nhau nhưng máy coi là
    khác, thiếu bước này thì so khớp thất bại trong im lặng."""
    s = unicodedata.normalize("NFC", s).lower()
    return re.sub(r"\s+", " ", s).strip()


def quote_ok(quote: str, text: str) -> bool:
    """Quote có là trích dẫn nguyên văn của text không.

    Quote được phép chứa `...` để nối các mảnh cách xa nhau (đề v1 đã dùng);
    khi đó từng mảnh phải xuất hiện trong text THEO ĐÚNG THỨ TỰ — đảo thứ tự
    là ghép bằng chứng sai ngữ cảnh.
    """
    t = norm_text(text)
    pos = 0
    for frag in (f.strip() for f in quote.split("...")):
        if not frag:
            continue
        idx = t.find(norm_text(frag), pos)
        if idx < 0:
            return False
        pos = idx + len(norm_text(frag))
    return True


def validate_quotes(questions: list[dict[str, Any]], corpus_root: Path) -> list[str]:
    """Kiểm mọi câu có quote. Trả list lỗi, rỗng nếu sạch.

    Câu không khai nguồn (out_of_scope, trap) được bỏ qua — chúng không có
    bằng chứng để kiểm.
    """
    errs: list[str] = []
    cache: dict[str, str | None] = {}

    def read(rel: str) -> str | None:
        if rel not in cache:
            p = corpus_root / rel
            cache[rel] = p.read_text(encoding="utf-8") if p.is_file() else None
        return cache[rel]

    for q in questions:
        qid = q.get("id", "?")
        pairs: list[tuple[str, str]] = []
        if q.get("sources"):
            for rel in q["sources"]:
                quote = (q.get("quotes") or {}).get(rel)
                if quote is None:
                    errs.append(f"{qid}: thiếu quote cho {rel}")
                    continue
                pairs.append((rel, quote))
        elif q.get("source"):
            # Quy ước v1 (giữ nguyên theo N4 — không sửa `source` của đề đã đóng
            # băng): `source` mở đầu bằng "(" — ví dụ "(toàn bộ corpus)",
            # "(nhiều file)" — là LỜI KHAI, không phải đường dẫn: câu hỏi kiểu
            # tổng quan không có một file đơn lẻ nào chứa trọn đáp án, nên không
            # có bằng chứng nguyên văn để kiểm. Bỏ qua thay vì báo lỗi.
            if q["source"].startswith("("):
                pass
            elif q.get("quote"):
                pairs.append((q["source"], q["quote"]))
            else:
                errs.append(f"{qid}: có source nhưng thiếu quote")
        for rel, quote in pairs:
            text = read(rel)
            if text is None:
                errs.append(f"{qid}: file nguồn không tồn tại trong corpus: {rel}")
            elif not quote_ok(quote, text):
                errs.append(f"{qid}: quote không phải trích dẫn nguyên văn của {rel}")
    return errs
