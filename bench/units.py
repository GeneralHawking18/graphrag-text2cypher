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


def la_tieu_de(x: Any) -> bool:
    """Đơn vị (dict hoặc QuestionResult) có tính vào con số tiêu đề không."""
    get = x.get if isinstance(x, dict) else lambda k, d=None: getattr(x, k, d)
    return get("group") in HEADLINE_GROUPS and get("cham", "chuoi") == "chuoi"
