def prose(body):
    # Preserve content tables: proofread pages sometimes put real paragraphs inside them.
    for el in list(body.xpath('.//style|.//script|.//*[contains(@class,"ws-noexport") or contains(@class,"noprint") or contains(@class,"pagenum") or contains(@class,"license") or contains(@class,"navbox") or contains(@class,"headertemplate") or contains(@class,"ws-header") or @id="headerContainer" or @id="header"]')):
        if el.getparent() is not None:el.getparent().remove(el)
    for el in body.xpath('.//br'):el.tail=' \uE000 '+(el.tail or '')
    blocks=body.xpath('.//p')
    texts=[' '.join(p.text_content().split()).replace('\uE000','\n') for p in blocks]
    return '\n\n'.join(t for t in texts if t),len([t for t in texts if t])
