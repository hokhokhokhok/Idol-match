"""Top 5 메일 브리핑 (SMTP).

필요한 환경변수: SMTP_HOST, SMTP_PORT(기본 587), SMTP_USER, SMTP_PASSWORD, MAIL_FROM, MAIL_TO(쉼표로 여러 명)
선택: SMTP_SSL=1 (465 포트 SSL), DASHBOARD_URL
"""
from __future__ import annotations

import html
import os
import smtplib
import ssl
from email.message import EmailMessage

TYPE_LABEL = {"paper": "논문", "preprint": "프리프린트", "trial": "임상시험", "patent": "특허", "product": "제품"}


def top_items(day: dict, weights: dict) -> list[dict]:
    th = weights["briefing_threshold"]
    # 메일은 GLP-1 관련 항목만 (glp1 표시가 없는 옛 데이터는 그대로 통과)
    items = [i for i in day.get("items", []) if i.get("score", 0) >= th and i.get("glp1", True)]
    return sorted(items, key=lambda i: -i["score"])[: weights["top_n"]]


def render(day: dict, weights: dict, dashboard_url: str = "", recent: list[dict] | None = None) -> tuple[str, str, str]:
    top = top_items(day, weights)
    # 오늘 기준점 이상이 top_n보다 적으면 최근 7일 상위 항목으로 채운다 ("이번 주 다시 보기")
    th = weights["briefing_threshold"]
    seen = {i["id"] for i in top}
    extra = [i for i in sorted(recent or [], key=lambda x: -x.get("score", 0)) if i["id"] not in seen and i.get("score", 0) >= th and i.get("glp1", True)][: max(0, weights["top_n"] - len(top))]
    c = day.get("counts", {})
    subject = f"[GLP-1×뷰티 레이더] {day['date']} Top {len(top)} · 신규 {sum(c.values())}건" + (f" · 이번 주 {len(extra)}건" if extra else "")
    counts = " · ".join(f"{TYPE_LABEL.get(k, k)} {v}" for k, v in c.items() if v)

    rows_html, rows_txt = [], []
    def section(title):
        rows_html.append(f'<tr><td style="padding:16px 0 4px;font-size:13px;font-weight:700;color:#0d6e57">{html.escape(title)}</td></tr>')
        rows_txt.append(f"[{title}]")
    if not top and extra:
        rows_html.append(f'<tr><td style="padding:12px 0;color:#666">오늘은 {th}점 이상 신규 항목이 없습니다.</td></tr>')
        rows_txt.append(f"오늘은 {th}점 이상 신규 항목이 없습니다.")
    for n, it in enumerate(top + extra, 1):
        if n == len(top) + 1 and extra:
            section("이번 주 다시 보기")
        summ = it.get("summary_ko") or it.get("title", "")
        imp = it.get("implication") or ""
        flags = " · ".join(x for x in ["오젬픽 페이스" if it.get("face") else "", "직접 비교" if it.get("head_to_head") else "", "체중 독립" if it.get("weight_independent") == "yes" else ""] if x)
        rows_html.append(
            f"""<tr><td style="padding:12px 0;border-bottom:1px solid #e5e5e5">
<div style="font-size:12px;color:#666">{n}. {it['score']}점 · 축 {html.escape(it.get('axis', ''))} · {TYPE_LABEL.get(it['type'], it['type'])} · {html.escape(it.get('journal', ''))}{(' · <b style="color:#0d6e57">' + flags + '</b>') if flags else ''}</div>
<div style="font-size:15px;font-weight:600;margin:4px 0">{html.escape(summ)}</div>
<div style="font-size:13px;color:#333">{html.escape(it.get('title', ''))}</div>
{f'<div style="font-size:13px;color:#222;background:#f3f5f3;border-radius:6px;padding:6px 8px;margin-top:6px;line-height:1.6">{html.escape(it.get("abstract_ko", ""))}</div>' if it.get("abstract_ko") else ''}
{f'<div style="font-size:13px;color:#0b6b4f;margin-top:4px">→ {html.escape(imp)}</div>' if imp else ''}
{f'<div style="font-size:13px;color:#333;margin-top:4px">다음 실험: {html.escape(it.get("next_experiment", ""))}</div>' if it.get("next_experiment") else ''}
<div style="font-size:12px;margin-top:4px"><a href="{html.escape(it['url'])}">원문 보기</a></div>
</td></tr>"""
        )
        rows_txt.append(f"{n}. [{it['score']}점/{it.get('axis', '')}] {summ}\n   {it.get('title', '')}\n   → {imp}\n   {it['url']}")

    if not top and not extra:
        rows_html.append(f'<tr><td style="padding:12px 0;color:#666">오늘은 {weights["briefing_threshold"]}점 이상 항목이 없습니다.</td></tr>')
        rows_txt.append(f"오늘은 {weights['briefing_threshold']}점 이상 항목이 없습니다.")

    link_html = f'<p><a href="{html.escape(dashboard_url)}">대시보드에서 전체 보기</a></p>' if dashboard_url else ""
    body_html = f"""<!doctype html><html><body style="font-family:-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif;max-width:640px;margin:0 auto;padding:16px;color:#111">
<h2 style="margin:0 0 4px">GLP-1 × 뷰티 데일리 레이더</h2>
<div style="color:#666;font-size:13px">{day['date']} · {counts or '신규 없음'}</div>
<table style="width:100%;border-collapse:collapse;margin-top:8px">{''.join(rows_html)}</table>
{link_html}
<p style="font-size:11px;color:#888">초록 기반 AI 요약입니다. 중요한 건은 원문을 확인하세요.</p>
</body></html>"""
    body_txt = f"GLP-1 × 뷰티 데일리 레이더 {day['date']}\n{counts}\n\n" + "\n\n".join(rows_txt)
    if dashboard_url:
        body_txt += f"\n\n대시보드: {dashboard_url}"
    return subject, body_txt, body_html


def send(subject: str, body_txt: str, body_html: str) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    pwd = os.environ.get("SMTP_PASSWORD")
    sender = os.environ.get("MAIL_FROM") or user
    to = [a.strip() for a in os.environ["MAIL_TO"].split(",") if a.strip()]

    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, ", ".join(to)
    msg.set_content(body_txt)
    msg.add_alternative(body_html, subtype="html")

    ctx = ssl.create_default_context()
    if os.environ.get("SMTP_SSL") == "1" or port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=60) as s:
            if user:
                s.login(user, pwd)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=60) as s:
            s.starttls(context=ctx)
            if user:
                s.login(user, pwd)
            s.send_message(msg)
