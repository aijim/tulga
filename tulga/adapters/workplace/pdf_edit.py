"""Bounded PDF page removal. Output is a new document, not a lossless edit."""
import io
import json
from pypdf import PdfReader, PdfWriter


def remove_pdf_pages(source, pages_json):
    if not isinstance(source,bytes) or len(source)>10_000_000 or not source.startswith(b'%PDF'):
        raise ValueError('invalid or oversized PDF')
    pages=json.loads(pages_json)
    if not isinstance(pages,list) or not 1<=len(pages)<=1000 or any(type(x) is not int or x<1 for x in pages) or len(set(pages))!=len(pages):
        raise ValueError('unique 1-based page numbers required')
    reader=PdfReader(io.BytesIO(source),strict=True)
    if reader.is_encrypted:raise ValueError('encrypted PDF is unsupported')
    if '/AcroForm' in reader.trailer['/Root']:raise ValueError('forms or signatures require a dedicated PDF editor')
    count=len(reader.pages)
    if count>10000 or any(p>count for p in pages) or len(pages)>=count:raise ValueError('invalid pages or empty result')
    writer=PdfWriter()
    for index,page in enumerate(reader.pages,1):
        if index not in pages:writer.add_page(page)
    # Page cloning is intentionally distinguished from preserving the full
    # document catalog, outlines, embedded files, signatures, or tagged structure.
    if reader.metadata:
        metadata={str(k):str(v) for k,v in reader.metadata.items() if isinstance(v,str)}
        if metadata:writer.add_metadata(metadata)
    output=io.BytesIO();writer.write(output);data=output.getvalue()
    if len(data)>10_000_000:raise ValueError('output PDF too large')
    return data,{'original_pages':count,'removed_pages':sorted(pages),'remaining_pages':count-len(pages),
                 'fidelity':'page content cloned; document structure, outlines, attachments and signatures are not guaranteed'}
