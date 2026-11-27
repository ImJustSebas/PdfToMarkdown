# PdfToMarkdown

Aplicación de escritorio para convertir archivos PDF a Markdown, con interfaz Fluent Design. Usa [PySide6](https://doc.qt.io/qtforpython-6/), [PySide6-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets) y [MarkItDown](https://github.com/microsoft/markitdown).

## Características

- Conversión de varios PDFs en un solo lote.
- Barra de progreso y estado por archivo.
- Cancelación entre archivos.
- Los PDFs originales no se modifican ni se borran.
- No sobrescribe: si `nombre.md` ya existe, crea `nombre (1).md`.
- Tema claro u oscuro según el sistema.

## Requisitos

- Windows
- Python 3.10 o superior

## Instalación

```bash
git clone https://github.com/ImJustSebas/PdfToMarkdown.git
cd PdfToMarkdown
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Uso

```bash
python main.py
```

1. Pulsa **Agregar PDFs** (`Ctrl+O`).
2. Elige la carpeta de destino con **Cambiar**.
3. Pulsa **Convertir** (`Ctrl+Enter`).

## Limitaciones

Los PDFs escaneados (solo imágenes) no tienen texto extraíble y muestran un error. La aplicación no incluye OCR.

## Estructura

```
main.py             Punto de entrada
requirements.txt    Dependencias
PdfToMarkdown/
  app.py            Ventana principal
  widgets.py        Fila de archivo
  converter.py      Lógica de conversión (sin interfaz)
```
