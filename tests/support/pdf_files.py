"""Small PDFs that really open, for uploads."""


def small_pdf(note: str = "", *, size: int = 0) -> bytes:
    """A one-page PDF. ``note`` tells one from another; ``size`` pads it to exactly that many bytes."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>",
    ]

    def build(padding: int) -> bytes:
        out = bytearray(b"%PDF-1.4\n%" + note.encode() + b" " * padding + b"\n")
        offsets = []
        for number, body in enumerate(objects, 1):
            offsets.append(len(out))
            out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
        start = len(out)
        out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
        out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
        out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, start)
        return bytes(out)

    padding = 0
    while size and len(made := build(padding)) != size:
        padding += size - len(made)  # a longer file also has longer offsets, so this may take a second turn
    return build(padding)
