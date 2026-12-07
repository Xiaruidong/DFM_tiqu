"""
历史任务存储模块（JSON文件存储）
"""
import json
import time
from pathlib import Path
from typing import List, Dict, Optional

HISTORY_DIR = Path(__file__).parent.parent / "history"
HISTORY_DIR.mkdir(exist_ok=True)


def save_history(filename: str, result: dict, strategy: str = "") -> str:
    """保存提取结果到历史记录，返回任务ID"""
    task_id = str(int(time.time() * 1000))
    record = {
        "id": task_id,
        "filename": filename,
        "strategy": strategy,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "extracted_data": result
    }
    file_path = HISTORY_DIR / f"{task_id}.json"
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    print(f"历史记录已保存: {file_path}")
    return task_id


def list_history() -> List[Dict]:
    """获取历史任务列表（摘要信息，不含完整数据）"""
    records = []
    for file_path in sorted(HISTORY_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            records.append({
                "id": data.get("id", file_path.stem),
                "filename": data.get("filename", "未知文件"),
                "strategy": data.get("strategy", ""),
                "created_at": data.get("created_at", ""),
                "summary": _summarize(data.get("extracted_data", {}))
            })
        except Exception as e:
            print(f"读取历史记录失败 {file_path}: {e}")
            continue
    return records


def get_history(task_id: str) -> Optional[Dict]:
    """获取单个历史任务完整详情"""
    file_path = HISTORY_DIR / f"{task_id}.json"
    if not file_path.exists():
        return None
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"读取历史详情失败 {task_id}: {e}")
        return None


def delete_history(task_id: str) -> bool:
    """删除历史任务"""
    file_path = HISTORY_DIR / f"{task_id}.json"
    if file_path.exists():
        file_path.unlink()
        return True
    return False


def _summarize(extracted_data: dict) -> dict:
    """生成提取结果的摘要统计"""
    data = extracted_data.get("extracted_data", extracted_data)
    if not isinstance(data, dict):
        return {"dimension_count": 0, "requirement_count": 0, "has_material": False}

    dims = data.get("dimensions", {})
    rows = dims.get("rows", []) if isinstance(dims, dict) else []
    reqs = data.get("technical_requirements", [])
    material = data.get("material_coating", {})
    pages = data.get("metadata", {}).get("pages") if isinstance(data.get("metadata"), dict) else None

    page_count = 0
    if isinstance(pages, list) and pages:
        page_count = len(pages)
        for page in pages:
            if isinstance(page, dict):
                pd = page.get("dimensions", {})
                rows += pd.get("rows", []) if isinstance(pd, dict) else []
                reqs += page.get("technical_requirements", []) or []

    return {
        "dimension_count": len(rows),
        "requirement_count": len(reqs),
        "has_material": bool(material.get("材料") or material.get("raw_markdown")),
        "page_count": page_count
    }
