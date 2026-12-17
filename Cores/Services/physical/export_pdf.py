import math,os,shutil,tempfile
from Cores.Services.physical import export_html as _export_html
from Cores.Services.physical import kinds as _kinds
from Cores.Services.physical import model as _model
from Cores.Services.physical import render as _render
from Cores.Services.physical import store as _store
from Cores.Services.physical import transfer as _transfer
PAPER=(210.0,297.0)
MARGIN=12.0
TABLES=(("pin","Pins"),("device","Devices"),("camera","Cameras"))
ENGINES=("auto","native","fallback")
MASKED_NOTE="Personal data is masked in this export."
def rows(shot,kind):
    out=[]
    for floor in shot["floors"]:
        for entry in floor["items"]:
            item=entry["item"]
            if item["kind"]!=kind:continue
            card=entry["card"] or {}
            out.append({"name":card.get("title",""),"type":_kinds.label(kind,(item.get("data") or {}).get("type","")),"floor":floor["name"],"fields":[(field["label"],field["value"]) for field in card.get("fields") or []],"missing":list(card.get("missing") or []),"source":item.get("source","operator")})
    return out
def _meta(shot):return " · ".join(part for part in (shot["map"]["target"],shot["map"]["project"],"Exported "+shot["exported_at"][:10]) if part)
def print_html(shot):
    escape=_render.escape
    parts=['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>'+escape(shot["map"]["name"])+"</title><style>"+_export_html.fonts_css()+_export_html.read_asset("print.css")+"</style></head><body>"]
    for position,floor in enumerate(shot["floors"]):
        parts.append('<section class="page">')
        if position==0:
            parts.append("<h1>"+escape(shot["map"]["name"])+'</h1><p class="meta">'+escape(_meta(shot))+"</p>")
            if shot["masked"]:parts.append('<p class="notice">'+MASKED_NOTE+"</p>")
        parts.append("<h2>"+escape(floor["name"])+'</h2><p class="meta">'+escape("%g m by %g m, %d items"%(floor["width_m"],floor["depth_m"],len(floor["items"])))+'</p><div class="plan-frame">'+_render.floor_svg(floor,floor["items"])+'</div><ul class="legend">')
        for label,paint in _render.legend(floor["items"]):parts.append('<li><svg viewBox="0 0 10 10"><rect width="10" height="10" rx="2" fill="'+paint+'"/></svg>'+escape(label)+"</li>")
        parts.append("</ul></section>")
    parts.append('<section class="page">')
    for kind,title in TABLES:
        found=rows(shot,kind)
        parts.append("<h2>"+title+" ("+str(len(found))+")</h2>")
        if not found:
            parts.append('<p class="empty">None on this map.</p>');continue
        parts.append("<table><thead><tr><th>Name</th><th>Type</th><th>Floor</th><th>Data</th><th>Missing</th></tr></thead><tbody>")
        for row in found:parts.append("<tr><td>"+escape(row["name"])+("<br>(AI suggested)" if row["source"]=="ai" else "")+"</td><td>"+escape(row["type"])+"</td><td>"+escape(row["floor"])+"</td><td>"+"<br>".join(escape(label)+": "+escape(value) for label,value in row["fields"])+'</td><td class="missing">'+escape(", ".join(row["missing"]))+"</td></tr>")
        parts.append("</tbody></table>")
    parts.append("</section></body></html>")
    return "".join(parts)
def write_native(shot,path):
    from Cores.Services import report_pdf_native as _native
    engine=_native.engine()
    if not engine:raise _native.NativeUnavailable("No print engine on this platform.")
    folder=tempfile.mkdtemp(prefix="loya_physical_")
    try:
        try:os.chmod(folder,0o700)
        except OSError:pass
        job={"html":print_html(shot),"pdf":os.path.join(folder,"map.pdf"),"paper":PAPER,"margins":(MARGIN,MARGIN,MARGIN,MARGIN)}
        if engine=="chromium":
            job["file"]=os.path.join(folder,"map.html")
            with open(job["file"],"w",encoding="utf-8",newline="\n") as handle:handle.write(job["html"])
        _native.print_jobs([job])
        if not os.path.isfile(job["pdf"]) or os.path.getsize(job["pdf"])<100:raise _native.NativeUnavailable("The print engine wrote no PDF.")
        with open(job["pdf"],"rb") as handle:_transfer._write(path,handle.read())
        return engine
    finally:shutil.rmtree(folder,ignore_errors=True)
class _Writer:
    def __init__(self):
        from fpdf import FPDF
        from Cores.Services import report_export_pdf as _report_pdf
        self.safe=_report_pdf.latin1_safe
        self.pdf=FPDF(orientation="P",unit="mm",format="A4")
        self.pdf.set_auto_page_break(True,MARGIN)
        self.pdf.set_margins(MARGIN,MARGIN,MARGIN)
        self.font="Helvetica";self.unicode=False
        try:
            folder=os.path.join(_export_html._root(),"Assets","fonts")
            self.pdf.add_font("loya","",os.path.join(folder,"LoyaSans-Regular.ttf"))
            self.pdf.add_font("loya","B",os.path.join(folder,"LoyaSans-Bold.ttf"))
            self.font="loya";self.unicode=True
        except Exception:self.font="Helvetica"
        self.width=PAPER[0]-2*MARGIN
    def text(self,value):
        value=str(value if value is not None else "")
        if self.unicode:
            try:
                font=self.pdf.fonts.get("loya")
                known=getattr(font,"cmap",None)
                if known is not None:return "".join(char if ord(char) in known or char in "\n " else self.safe(char) for char in value)
            except Exception:pass
            return value
        return self.safe(value)
    def style(self,size,bold=False,color=(18,23,42)):
        self.pdf.set_font(self.font,"B" if bold else "",size)
        self.pdf.set_text_color(*color)
    def line(self,value,size=10,bold=False,color=(18,23,42),gap=1.5):
        self.style(size,bold,color)
        self.pdf.set_x(MARGIN)
        self.pdf.multi_cell(self.width,size*0.45,self.text(value),new_x="LMARGIN",new_y="NEXT")
        self.pdf.ln(gap)
def _rgb(value):return tuple(int(value[index:index+2],16) for index in (1,3,5))
def _soft(color,share=0.82):return tuple(int(part+(255-part)*share) for part in color)
def _draw_floor(writer,floor):
    pdf=writer.pdf
    top=pdf.get_y()+1;room=PAPER[1]-MARGIN-top-22
    scale=min(writer.width/float(floor["width_m"]),room/float(floor["depth_m"]))
    left=MARGIN+(writer.width-float(floor["width_m"])*scale)/2
    def at(x,y):return left+x*scale,top+y*scale
    pdf.set_draw_color(159,179,200);pdf.set_fill_color(247,249,252);pdf.set_line_width(0.3)
    pdf.rect(left,top,float(floor["width_m"])*scale,float(floor["depth_m"])*scale,style="DF")
    labels=[]
    for entry in sorted(floor["items"],key=lambda found:_render.LAYERS.get(found["item"]["kind"],5)):
        item=entry["item"];kind=item["kind"];shape=_kinds.shape(kind);data=item.get("data") or {}
        paint=_rgb(_render.color(item))
        pdf.set_draw_color(*paint);pdf.set_fill_color(*_soft(paint,0.9 if kind in ("room","zone") else 0.6));pdf.set_line_width(0.25)
        name=data.get("name","")
        if shape=="box":
            pdf.polygon([at(x,y) for x,y in _render.corners(item)],style="DF")
            if kind=="zone":labels.append((item["x"]+item["w"]/2,item["y"]+0.45,name or _kinds.label(kind,data.get("type","")),6))
            elif kind=="room":labels.append((item["x"]+item["w"]/2,item["y"]+item["h"]/2,name or _kinds.label(kind),7))
            elif name:labels.append((item["x"]+item["w"]/2,item["y"]+item["h"]+0.28,name,5.5))
        elif shape=="line":
            if kind=="wall":
                pdf.set_draw_color(30,58,138);pdf.set_line_width(max(0.4,float(item["w"] or 0.2)*scale))
            elif kind=="measure":
                pdf.set_draw_color(79,89,106);pdf.set_line_width(0.15)
                labels.append(((item["x"]+item["u"])/2,(item["y"]+item["v"])/2,"%.2f m"%math.hypot(item["u"]-item["x"],item["v"]-item["y"]),5.5))
            else:
                pdf.set_draw_color(*((180,83,9) if kind=="door" else (15,118,110)));pdf.set_line_width(0.7)
            start=at(item["x"],item["y"]);end=at(item["u"],item["v"])
            pdf.line(start[0],start[1],end[0],end[1])
        elif kind=="camera":
            pdf.set_fill_color(*_soft(paint,0.93));pdf.set_line_width(0.15)
            with pdf.rect_clip(left,top,float(floor["width_m"])*scale,float(floor["depth_m"])*scale):pdf.polygon([at(x,y) for x,y in _render.cone(item)],style="DF")
            center=at(item["x"],item["y"])
            pdf.set_fill_color(*paint);pdf.ellipse(center[0]-1,center[1]-1,2,2,style="F")
            if name:labels.append((item["x"],item["y"]+0.5,name,5.5))
        elif kind=="pin":
            center=at(item["x"],item["y"])
            pdf.set_fill_color(255,255,255);pdf.set_line_width(0.4);pdf.ellipse(center[0]-1.6,center[1]-1.6,3.2,3.2,style="DF")
            shown=(entry.get("card") or {}).get("title","") or name
            if shown:labels.append((item["x"],item["y"]+0.62,shown,5.5))
        elif name:labels.append((item["x"],item["y"],name,6.5))
    for x,y,value,size in labels:
        writer.style(size,False,(18,23,42))
        value=writer.text(str(value)[:28])
        width=pdf.get_string_width(value)
        px,py=at(x,y)
        pdf.text(max(MARGIN,min(PAPER[0]-MARGIN-width,px-width/2)),py+size*0.12,value)
    pdf.set_y(top+float(floor["depth_m"])*scale+3)
    found=_render.legend(floor["items"])
    if found:writer.line("Legend: "+", ".join(label for label,_paint in found),8,False,(79,89,106))
def _table(writer,title,found):
    pdf=writer.pdf
    writer.line(title+" ("+str(len(found))+")",12,True,gap=1)
    if not found:
        writer.line("None on this map.",9,False,(79,89,106),3);return
    widths=(34,24,24,66,38)
    writer.style(8,True)
    pdf.set_fill_color(232,237,246)
    with pdf.table(col_widths=widths,width=writer.width,align="LEFT",line_height=4,first_row_as_headings=True,borders_layout="HORIZONTAL_LINES",text_align="LEFT") as table:
        row=table.row()
        for heading in ("Name","Type","Floor","Data","Missing"):row.cell(heading)
        writer.style(8,False)
        for entry in found:
            row=table.row()
            row.cell(writer.text(entry["name"]+(" (AI suggested)" if entry["source"]=="ai" else "")))
            row.cell(writer.text(entry["type"]))
            row.cell(writer.text(entry["floor"]))
            row.cell(writer.text("\n".join(label+": "+str(value) for label,value in entry["fields"]) or "-"))
            row.cell(writer.text(", ".join(entry["missing"]) or "-"))
    pdf.ln(4)
def write_fallback(shot,path):
    writer=_Writer()
    pdf=writer.pdf
    pdf.set_title(writer.safe(shot["map"]["name"]));pdf.set_creator("LOYA NG")
    for position,floor in enumerate(shot["floors"]):
        pdf.add_page()
        if position==0:
            writer.line(shot["map"]["name"],18,True,gap=1)
            writer.line(_meta(shot),9,False,(79,89,106))
            if shot["masked"]:writer.line(MASKED_NOTE,8.5,False,(180,83,9))
        writer.line(floor["name"],13,True,gap=0.5)
        writer.line("%g m by %g m, %d items"%(floor["width_m"],floor["depth_m"],len(floor["items"])),9,False,(79,89,106))
        pdf.set_auto_page_break(False)
        _draw_floor(writer,floor)
        pdf.set_auto_page_break(True,MARGIN)
    pdf.add_page()
    for kind,title in TABLES:_table(writer,title,rows(shot,kind))
    _transfer._write(path,bytes(pdf.output()))
    return "fallback"
def export_pdf(uid,path,include_photos=False,unmask=False,engine="fallback"):
    _model.require_unlocked()
    engine=engine if engine in ENGINES else "fallback"
    shot=_transfer.snapshot(uid,bool(unmask),bool(include_photos),True)
    if not shot["floors"]:raise ValueError("Add a floor before exporting the map.")
    used="";reason=""
    if engine in ("auto","native"):
        try:used=write_native(shot,path)
        except Exception as error:
            if engine=="native":raise ValueError("The print engine could not create the PDF: "+_model.text(error,200)) from None
            reason=_model.text(error,200) or error.__class__.__name__
    if not used:used=write_fallback(shot,path)
    _store.audit("physical_export",map=shot["map"]["uid"],format="pdf",engine=used,personal="full" if not shot["masked"] else "masked",items=shot["items"])
    return {"ok":True,"path":path,"masked":shot["masked"],"photos":shot["photos"],"engine":used,"reason":reason,"pages":len(shot["floors"])+1}
