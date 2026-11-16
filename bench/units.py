"""Đơn vị chấm: mở câu hỏi của đề thành danh sách phẳng để chấm và tổng hợp.

Một câu của đề không luôn là một lần chấm: câu hội thoại nhiều lượt cho n lần chấm,
câu gõ lỗi mượn đáp án của câu gốc. Module này chỉ làm phép "mở" đó, không chấm gì
và không import `run_bench` (để `run_bench` import được nó).
"""
import copy
from typing import Any

# Các nhóm tính vào con số tiêu đề — chỉ khi đơn vị được chấm bằng chuỗi (cham == "chuoi").
HEADLINE_GROUPS = frozenset(
    {"single_hop", "multi_hop", "cross_doc", "overview", "structured", "multi_turn", "real"}
)

# Các trường biến thể gõ lỗi thừa hưởng từ câu gốc (câu hỏi thì giữ riêng).
_TRUONG_THUA_HUONG = ("expect_all", "expect_any", "source", "sources", "source_any")


def _dong_goi(u: dict[str, Any], chain: str, turn: int,
              variant_of: str = "", variant: str = "") -> dict[str, Any]:
    u["chain"] = chain
    u["turn"] = turn
    u["variant_of"] = variant_of
    u["variant"] = variant
    u["cham"] = "giam_khao" if u.get("claims") else "chuoi"
    return u


def mo_don_vi(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mở danh sách câu hỏi thành đơn vị chấm phẳng, giữ thứ tự đề."""
    theo_id = {q.get("id"): q for q in questions}
    out: list[dict[str, Any]] = []
    for q in questions:
        group = q.get("group")
        if group == "multi_turn" and q.get("turns"):
            goc = {k: v for k, v in q.items() if k != "turns"}
            for i, turn in enumerate(q["turns"], start=1):
                u = copy.deepcopy(goc)
                u.update(copy.deepcopy(turn))
                u["id"] = f"{q['id']}.{i}"
                out.append(_dong_goi(u, chain=q["id"], turn=i))
        elif group == "robustness":
            u = copy.deepcopy(q)
            goc = theo_id.get(q.get("variant_of"))
            if goc:
                for k in _TRUONG_THUA_HUONG:
                    if k in goc:
                        u[k] = copy.deepcopy(goc[k])
            out.append(_dong_goi(u, chain="", turn=0,
                                 variant_of=q.get("variant_of", ""),
                                 variant=q.get("variant", "")))
        else:
            out.append(_dong_goi(copy.deepcopy(q), chain="", turn=0))
    return out


LOI_VAN_CHUYEN = "lỗi vận chuyển"


def la_loi_van_chuyen(text: str) -> bool:
    """Câu trả lời không phải bài làm: lỗi tầng vận chuyển (`__ERROR__`) hoặc rỗng.

    Những câu này là "không có số đo" — chấm theo nội dung thì đậu oan (chuỗi lỗi HTTP
    chứa đúng chuỗi đáp án) hoặc bị gán nhãn Bịa / đoán bừa / hỏng-truy-xuất.
    """
    return not text.strip() or text.startswith("__ERROR__")


def ket_qua_loi_van_chuyen(r: dict[str, Any]) -> bool:
    """Một dòng kết quả (dict từ file) có phải lỗi vận chuyển không.

    Dòng đã chấm sau C1 mang `reason == LOI_VAN_CHUYEN`; dòng cũ hơn thì nhìn câu trả
    lời — nhưng chỉ khi dòng CÓ trường `answer` (file v1–v3 và dữ liệu dựng tay có thể
    không có, vắng trường không có nghĩa là trả lời rỗng).
    """
    if r.get("reason") == LOI_VAN_CHUYEN:
        return True
    return isinstance(r.get("answer"), str) and la_loi_van_chuyen(r["answer"])


def la_he_duoc_toi_uu(run: dict[str, Any]) -> bool:
    """File kết quả có phải của hệ được tối ưu không — bài làm của nó trên `holdout` không
    được in hay đưa cho người đọc.

    Quyết định bởi trường `duoc_toi_uu` (thuộc tính của adapter, ghi vào file lúc đo);
    file cũ không có trường này thì rơi về so `system == "chatbot"`.
    """
    if "duoc_toi_uu" in run:
        return run["duoc_toi_uu"] is True
    return run.get("system") == "chatbot"


def la_tieu_de(x: Any) -> bool:
    """Đơn vị (dict hoặc QuestionResult) có tính vào con số tiêu đề không."""
    get = x.get if isinstance(x, dict) else lambda k, d=None: getattr(x, k, d)
    return get("group") in HEADLINE_GROUPS and get("cham", "chuoi") == "chuoi"
