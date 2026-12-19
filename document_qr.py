"""Signed Lendwell sandbox proofs. Only issuer-authenticated bytes reach the PDF parser."""
import base64
import binascii
import hashlib
import re
import secrets

from ledger import digest
from service import Problem, check


MAX_BYTES = 100_000
DOCUMENT_NAME = 'QR-verified demo proof'
ISSUER = 'Lendwell demo authority'
SEAL = re.compile(rb'%LW-SIG-1 ([0-9a-f]{128})\n(startxref\n[0-9]+\n%%EOF\n?)\Z')


def libraries():
    try:
        import cv2
        import numpy as np
        import pymupdf
        return cv2, np, pymupdf
    except ImportError:
        raise Problem('QR verification unavailable. Install the project requirements and restart.', 503) from None


def qr_value(uid, kind, reference):
    # No personal information or external URL in the code.
    binding = digest(['lendwell-proof-v1', uid, kind, reference])[:32].upper()
    return f'LW1:{reference}:{binding}'


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def signature_input(data):
    return dict(purpose='lendwell-demo-pdf-v1', sha256=fingerprint(data))


def issue(chain, uid, kind, altered=False):
    # Only offer a sample after the same decoder used on upload can read it.
    for attempt in range(5):
        # Both downloads for this borrower show the same reference and QR.
        reference = digest(chain.sign(['demo-proof-reference-v1', uid, kind, attempt]))[:16].upper()
        encoded, changed = _render(chain, uid, kind, altered, reference)
        try:
            verify(chain, uid, kind, encoded)
            return changed if altered else encoded
        except Problem as exc:
            if exc.status != 400:
                raise
    raise Problem('Cannot produce a readable QR code. Try downloading again.', 503)


def _render(chain, uid, kind, altered, reference):
    """Issue only a fixed synthetic template. Never sign user-supplied file contents."""
    cv, np, pdf = libraries()
    code = cv.QRCodeEncoder_create().encode(qr_value(uid, kind, reference))
    code = np.pad(code, 4, constant_values=255)
    ok, png = cv.imencode('.png', np.repeat(np.repeat(code, 6, axis=0), 6, axis=1))
    check(ok, 'Cannot create QR code.', 503)
    green, ink, muted = (.09,.29,.23), (.10,.18,.16), (.30,.39,.36)
    with pdf.open() as doc:
        page = doc.new_page(width=540, height=670)
        def text(x, y, value, size=12, color=ink, bold=False):
            page.insert_text((x,y), value, fontsize=size, color=color, fontname='hebo' if bold else 'helv')
        page.draw_rect((0,0,540,96), color=None, fill=green)
        text(36,57,'Lendwell',26,(1,1,1),True)
        text(365,54,'DEMO AUTHORITY',12,(.92,.95,.83),True)
        text(36,151,'Business statement' if kind=='Business' else 'Employment certificate',25,green,True)
        text(36,182,'Synthetic supporting document for a loan application.',13,muted)
        for y, label, value in [(230,'Borrower ID',uid), (267,'Profile',kind), (304,'Reference',reference)]:
            text(36,y,label,12,muted)
            text(174,y,value,13,ink,True)
        page.draw_line((36,335),(504,335),color=(.81,.86,.81))
        page.insert_image((30,357,236,563),stream=png.tobytes())
        text(253,410,'Verify this PDF',16,green,True)
        text(253,442,'Upload the original file in Lendwell.')
        text(253,466,'The issuer signature protects the file.')
        text(253,490,'The QR links it to the borrower.')
        text(36,620,'DEMO ONLY   /   No real employment, income or identity is certified.',11,muted,True)
        raw = doc.tobytes(deflate=True)
        signature = chain.sign(signature_input(raw))
        changed = None
        if altered:
            # Evaluation example: the original QR stays visible, the signed content changes.
            text(36,585,'ALTERED COPY - verification should fail',14,(.68,.16,.10),True)
            changed = doc.tobytes(deflate=True)
    return _seal(raw, signature), _seal(changed, signature) if altered else None


def _seal(raw, signature):
    before, marker, tail = raw.rpartition(b'startxref\n')
    check(marker and before.endswith(b'\n'), 'Cannot seal demo PDF.', 503)
    sealed = before + b'%LW-SIG-1 ' + signature.encode() + b'\n' + marker + tail
    check(len(sealed) <= MAX_BYTES, 'Demo PDF exceeds the upload limit.', 503)
    return base64.b64encode(sealed).decode('ascii')


def verify(chain, uid, kind, encoded):
    check(isinstance(encoded,str) and 0 < len(encoded) <= 4*((MAX_BYTES+2)//3),
          'Choose an original Lendwell demo PDF up to 100 KB.')
    try:
        data = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise Problem('Cannot read this upload. Choose the original PDF.') from None
    check(len(data)<=MAX_BYTES and data.startswith(b'%PDF-'), 'Choose a Lendwell demo PDF up to 100 KB.')
    seal = SEAL.search(data)
    check(seal, 'No valid Lendwell signature found. Only original signed demo PDFs can be verified.')
    original = data[:seal.start()] + seal[2]
    check(chain.valid(signature_input(original), seal[1].decode()),
          'Signature mismatch. The file has changed or comes from another issuer.')
    cv, np, pdf = libraries()
    try:
        with pdf.open(stream=data, filetype='pdf') as doc:
            check(len(doc)==1 and not doc.needs_pass, 'Expected a single-page demo proof.')
            for scale in (2, 1, 3):
                pix = doc[0].get_pixmap(matrix=pdf.Matrix(scale,scale), colorspace=pdf.csGRAY,
                                        clip=pdf.Rect(20,347,246,573), alpha=False)
                image = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height,pix.width)
                qr = cv.QRCodeDetector().detectAndDecode(image)[0]
                if qr:
                    break
    except (RuntimeError, ValueError, cv.error):
        raise Problem('Could not read the signed PDF or its QR code.') from None
    match = re.fullmatch(r'LW1:([A-F0-9]{16}):[A-F0-9]{32}', qr)
    check(match, 'Missing or unreadable Lendwell QR code.')
    check(secrets.compare_digest(qr, qr_value(uid,kind,match[1])),
          'The QR code does not match this borrower or profile type.')
    return dict(issuer=ISSUER, reference=match[1], sha256=fingerprint(data), verified=True)
