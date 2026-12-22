"""Write a small, self-contained one-page PDF for the CEF viewer test."""

import sys

content = b"""0 0 1 rg 16 16 180 200 re f
1 0 0 rg 236 90 136 64 re f
0 0 0 rg BT /F 28 Tf 50 245 Td (FF1 PDF test) Tj ET
"""
objects = [
    b"<< /Type /Catalog /Pages 2 0 R >>",
    b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 300] /Resources << /Font << /F 5 0 R >> >> /Contents 4 0 R >>",
    b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
    b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
]
pdf = bytearray(b"%PDF-1.4\n")
xref = bytearray(b"xref\n0 6\n0000000000 65535 f \n")
for i, obj in enumerate(objects, 1):
    xref += b"%010d 00000 n \n" % len(pdf)
    pdf += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
pdf += xref + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % len(pdf)
sys.stdout.buffer.write(pdf)
