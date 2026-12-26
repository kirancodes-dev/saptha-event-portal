"""Small PowerPoint files made by hand, for the tests of the certificate import."""
import io
import zipfile

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
EMPTY = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
         '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
A4 = (842, 595)


def emu(points) -> int:
    return round(points * 12700)


def frame(x, y, w, h, turn=0, flip='', tag='a:xfrm', inner=None) -> str:
    said = (f' rot="{round(turn * 60000)}"' if turn else '') + ''.join(f' flip{f}="1"' for f in flip)
    child = f'<a:chOff x="{emu(inner[0])}" y="{emu(inner[1])}"/><a:chExt cx="{emu(inner[2])}" cy="{emu(inner[3])}"/>' if inner else ''
    return f'<{tag}{said}><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/>{child}</{tag}>'


def solid(colour) -> str:
    return f'<a:solidFill><a:srgbClr val="{colour}"/></a:solidFill>' if colour else '<a:noFill/>'


def outline(colour, width=1, more='') -> str:
    return f'<a:ln w="{emu(width)}">{solid(colour)}{more}</a:ln>' if colour else '<a:ln><a:noFill/></a:ln>'


def words(text, size=18, colour='222222', font=None, al='l', bold=False, body='', levels='', more='') -> str:
    face = f'<a:latin typeface="{font}"/>' if font else ''
    paras = ''.join(f'<a:p><a:pPr algn="{al}"/><a:r><a:rPr lang="en-IN" sz="{round(size * 100)}"{" b=" + chr(34) + "1" + chr(34) if bold else ""}{more}>{solid(colour)}{face}</a:rPr>'
                    f'<a:t>{row}</a:t></a:r></a:p>' for row in text.split('\n'))
    return f'<p:txBody><a:bodyPr {body}/>{levels}{paras}</p:txBody>'


def shape(kind='rect', x=0, y=0, w=100, h=50, fill='1B365D', line=None, text='', turn=0, flip='', adjust=None, ph='', raw='', ln='') -> str:
    asked = ''.join(f'<a:gd name="{k}" fmla="val {v}"/>' for k, v in (adjust or {}).items())
    inside = (raw or f'<a:prstGeom prst="{kind}"><a:avLst>{asked}</a:avLst></a:prstGeom>') + (fill if fill and fill.startswith('<') else solid(fill))
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="x"/><p:cNvSpPr/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr>{frame(x, y, w, h, turn, flip)}{inside}'
            f'{ln or outline(line)}</p:spPr>{text}</p:sp>')


def placed(ph, text) -> str:
    """Words in a place of the layout: no form of their own."""
    return f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="x"/><p:cNvSpPr/><p:nvPr>{ph}</p:nvPr></p:nvSpPr><p:spPr/>{text}</p:sp>'


def picture(link, x, y, w, h, crop='', turn=0, flip='', more='') -> str:
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="3" name="p"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="{link}">{more}</a:blip>'
            f'<a:srcRect {crop}/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>{frame(x, y, w, h, turn, flip)}'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')


def group(inside, x, y, w, h, inner=None, turn=0, flip='') -> str:
    return (f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="4" name="g"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>'
            f'{frame(x, y, w, h, turn, flip, inner=inner or (x, y, w, h))}</p:grpSpPr>{inside}</p:grpSp>')


def _links(rows) -> str:
    return HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(
        f'<Relationship Id="{i}" Type="{REL}{kind}" Target="{goal}"{" TargetMode=" + chr(34) + "External" + chr(34) if goal.startswith(("http", "file")) else ""}/>'
        for i, kind, goal in rows) + '</Relationships>'


THEME = (f'<a:theme {NS} name="t"><a:themeElements><a:clrScheme name="c"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
         '<a:dk2><a:srgbClr val="1F2A44"/></a:dk2><a:lt2><a:srgbClr val="F4EFE4"/></a:lt2><a:accent1><a:srgbClr val="B8860B"/></a:accent1><a:accent2><a:srgbClr val="7A1F2B"/></a:accent2>'
         '<a:accent3><a:srgbClr val="2E7D5B"/></a:accent3><a:accent4><a:srgbClr val="3B5BA5"/></a:accent4><a:accent5><a:srgbClr val="8E44AD"/></a:accent5><a:accent6><a:srgbClr val="D35400"/></a:accent6>'
         '<a:hlink><a:srgbClr val="0000FF"/></a:hlink><a:folHlink><a:srgbClr val="800080"/></a:folHlink></a:clrScheme>'
         '<a:fontScheme name="f"><a:majorFont><a:latin typeface="Playfair Display"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
         '<a:minorFont><a:latin typeface="Montserrat"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
         '<a:fmtScheme name="m"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:gradFill><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"><a:lumMod val="110000"/></a:schemeClr></a:gs>'
         '<a:gs pos="100000"><a:schemeClr val="phClr"><a:lumMod val="70000"/></a:schemeClr></a:gs></a:gsLst><a:lin ang="5400000"/></a:gradFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
         '<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
         '<a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle>'
         '<a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
         '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')
MAP = ('<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" '
       'hlink="hlink" folHlink="folHlink"/>')
STYLES = ('<p:txStyles><p:titleStyle><a:lvl1pPr algn="ctr"><a:defRPr sz="4000" b="1"><a:solidFill><a:schemeClr val="tx2"/></a:solidFill><a:latin typeface="+mj-lt"/></a:defRPr></a:lvl1pPr></p:titleStyle>'
          '<p:bodyStyle><a:lvl1pPr marL="228600" indent="-228600"><a:spcBef><a:spcPts val="600"/></a:spcBef><a:buChar char="•"/><a:defRPr sz="1800"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="+mn-lt"/></a:defRPr></a:lvl1pPr>'
          '<a:lvl2pPr marL="685800" indent="-228600"><a:buChar char="–"/><a:defRPr sz="1400"><a:solidFill><a:schemeClr val="accent2"/></a:solidFill><a:latin typeface="+mn-lt"/></a:defRPr></a:lvl2pPr></p:bodyStyle>'
          '<p:otherStyle/></p:txStyles>')


def deck(*slides, size=A4, layout='', master='', background='', media=None, links=(), theme=THEME, extra=None) -> bytes:
    """A whole file. `slides` hold the shapes of each slide, `media` {name: bytes}, `links` [(id, kind, goal)] of every slide."""
    links = list(links)
    files = {
        '[Content_Types].xml': HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="jpeg" ContentType="image/jpeg"/><Default Extension="svg" ContentType="image/svg+xml"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        + ''.join(f'<Override PartName="/ppt/slides/slide{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' for n in range(1, len(slides) + 1)) + '</Types>',
        '_rels/.rels': _links([('rId1', 'officeDocument', 'ppt/presentation.xml')]),
        'ppt/presentation.xml': f'{HEAD}<p:presentation {NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId100"/></p:sldMasterIdLst><p:sldIdLst>'
        + ''.join(f'<p:sldId id="{255 + n}" r:id="rId{n}"/>' for n in range(1, len(slides) + 1))
        + f'</p:sldIdLst><p:sldSz cx="{emu(size[0])}" cy="{emu(size[1])}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        'ppt/_rels/presentation.xml.rels': _links([(f'rId{n}', 'slide', f'slides/slide{n}.xml') for n in range(1, len(slides) + 1)] + [('rId100', 'slideMaster', 'slideMasters/slideMaster1.xml')]),
        'ppt/theme/theme1.xml': HEAD + theme,
        'ppt/slideMasters/slideMaster1.xml': f'{HEAD}<p:sldMaster {NS}><p:cSld>{background}<p:spTree>{EMPTY}{master}</p:spTree></p:cSld>{MAP}<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>{STYLES}</p:sldMaster>',
        'ppt/slideMasters/_rels/slideMaster1.xml.rels': _links([('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml'), ('rId2', 'theme', '../theme/theme1.xml')]),
        'ppt/slideLayouts/slideLayout1.xml': f'{HEAD}<p:sldLayout {NS}><p:cSld><p:spTree>{EMPTY}{layout}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>',
        'ppt/slideLayouts/_rels/slideLayout1.xml.rels': _links([('rId1', 'slideMaster', '../slideMasters/slideMaster1.xml')]),
    }
    for n, inside in enumerate(slides, 1):
        files[f'ppt/slides/slide{n}.xml'] = f'{HEAD}<p:sld {NS}><p:cSld><p:spTree>{EMPTY}{inside}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
        files[f'ppt/slides/_rels/slide{n}.xml.rels'] = _links([('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml')] + links)
    files.update({f'ppt/media/{name}': data for name, data in (media or {}).items()})
    files.update(extra or {})
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()
