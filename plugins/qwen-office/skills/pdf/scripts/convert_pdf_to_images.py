"""Render each page of a PDF to page_N.png, at most 1000 px on the longer side.

Modified by Qwen Team, 2026: falls back to pypdfium2 when pdf2image is not installed,
and renders one page at a time.
"""

import os
import sys


def page_images(pdf_path, dpi=200):
    """Yield one PIL image per page."""
    try:
        from pdf2image import convert_from_path
    except ImportError:
        convert_from_path = None
    if convert_from_path is not None:
        yield from convert_from_path(pdf_path, dpi=dpi)
        return

    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(pdf_path)
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                yield page.render(scale=dpi / 72).to_pil()
            finally:
                page.close()
    finally:
        pdf.close()


def convert(pdf_path, output_dir, max_dim=1000):
    count = 0
    for i, image in enumerate(page_images(pdf_path)):
        width, height = image.size
        if width > max_dim or height > max_dim:
            scale_factor = min(max_dim / width, max_dim / height)
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            image = image.resize((new_width, new_height))

        image_path = os.path.join(output_dir, f"page_{i+1}.png")
        image.save(image_path)
        print(f"Saved page {i+1} as {image_path} (size: {image.size})")
        count += 1

    print(f"Converted {count} pages to PNG images")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: convert_pdf_to_images.py [input pdf] [output directory]")
        sys.exit(1)
    pdf_path = sys.argv[1]
    output_directory = sys.argv[2]
    convert(pdf_path, output_directory)
