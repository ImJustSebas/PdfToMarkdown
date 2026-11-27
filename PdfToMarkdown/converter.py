import threading
import traceback
from pathlib import Path
from typing import Callable

INSTALL_HINT = 'pip install "markitdown[pdf]"'


def load_markitdown():
    try:
        from markitdown import MarkItDown
    except ImportError:
        raise RuntimeError(
            f"Falta la librería 'markitdown'.\n\nInstala con:\n    {INSTALL_HINT}")
    try:
        import pdfminer
    except ImportError:
        raise RuntimeError(
            f"Falta 'pdfminer.six' (necesaria para PDFs).\n\nInstala con:\n    {INSTALL_HINT}")
    return MarkItDown


def validate_pdf(path: Path) -> str | None:
    if not path.is_file():
        return "no existe"
    if path.suffix.lower() != ".pdf":
        return "no es PDF"
    try:
        if path.stat().st_size == 0:
            return "vacío"
    except OSError as e:
        return str(e)
    return None


def unique_output_path(dest_dir: Path, stem: str) -> Path:
    candidate = dest_dir / f"{stem}.md"
    n = 1
    while candidate.exists():
        candidate = dest_dir / f"{stem} ({n}).md"
        n += 1
    return candidate


def check_writable(dest_dir: Path) -> str | None:
    test = dest_dir / ".PdfToMarkdown_write_test"
    try:
        test.write_text("ok", encoding="utf-8")
        test.unlink()
    except OSError as e:
        return str(e)
    return None


def convert_one(md, path: Path, dest_dir: Path) -> Path:
    if not path.is_file():
        raise FileNotFoundError(f"El archivo ya no existe: {path}")
    text = getattr(md.convert(str(path)), "text_content", "") or ""
    if not text.strip():
        raise ValueError(
            "El PDF no contiene texto extraíble (posiblemente escaneo de imágenes).")
    out = unique_output_path(dest_dir, path.stem)
    out.write_text(text, encoding="utf-8")
    return out


def run_batch(items: list, dest_dir: Path, markitdown_cls,
              cancel: threading.Event, emit: Callable[..., None]) -> None:
    total = len(items)
    ok = errors = 0
    details: list[str] = []
    cancelled = False
    try:
        md = markitdown_cls()
        for i, item in enumerate(items):
            if cancel.is_set():
                cancelled = True
                break
            emit("status", item, "running")
            emit("msg", f"Procesando {i + 1} de {total}: {item.path.name}")
            try:
                convert_one(md, item.path, dest_dir)
                emit("status", item, "ok")
                ok += 1
            except Exception as e:
                print(traceback.format_exc(), flush=True)
                details.append(f"• {item.path.name}: {type(e).__name__} – {e}")
                emit("status", item, "error")
                errors += 1
            emit("progress", (i + 1) / total)
    except Exception as e:
        print(traceback.format_exc(), flush=True)
        details.append(f"Error inesperado: {e}")
        errors = total - ok
    finally:
        emit("finish", {"ok": ok, "errors": errors, "total": total,
                        "cancelled": cancelled, "details": details})
