"""Render the edited REPORT.md without regenerating or overwriting its contents."""
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak

ROOT = Path(__file__).resolve().parents[1]
BLUE = colors.HexColor('#173B59')
TEAL = colors.HexColor('#167D8D')
LIGHT = colors.HexColor('#EDF4F7')


def diagram(source):
    nodes = {'users':(175,285),'sessions':(0,285),'wallet_entries':(350,285),
             'stores':(0,195),'orders':(175,195),'inventory':(0,105),
             'order_items':(175,105),'books':(175,15),'book_tags':(350,105),'book_pictures':(350,15)}
    labels = {'users':'PK user_id','sessions':'PK token_hash / FK user_id',
              'wallet_entries':'PK entry_id / FK user_id, order_id','stores':'PK store_id / FK owner_id',
              'orders':'PK order_id / FK buyer_id, store_id','inventory':'PK store_id + book_id',
              'order_items':'PK order_id + book_id','books':'PK book_id',
              'book_tags':'PK book_id + tag','book_pictures':'PK book_id + position'}
    d = Drawing(487,345)
    edges = re.findall(r'^\s*(\w+)\s+[|o{}-]+\s+(\w+)\s*:',source,re.M)
    if not edges:
        raise ValueError('No ER relationships found')
    for a,b in edges:
        ax,ay=nodes[a]; bx,by=nodes[b]
        cx,cy=ax+68.5,ay+24.5
        dx,dy=bx-ax,by-ay
        t=1/max(abs(dx)/68.5,abs(dy)/24.5)
        x1,y1=cx+dx*t,cy+dy*t
        x2,y2=cx+dx*(1-t),cy+dy*(1-t)
        d.add(Line(x1,y1,x2,y2,strokeColor=TEAL))
        length=(dx*dx+dy*dy)**0.5; ux,uy=dx/length,dy/length
        d.add(Polygon([x2,y2,x2-5*ux-2.3*uy,y2-5*uy+2.3*ux,
                       x2-5*ux+2.3*uy,y2-5*uy-2.3*ux],fillColor=TEAL,strokeColor=TEAL))
        d.add(String((x1+x2)/2+3,(y1+y2)/2+4,'1:N',fontName='CJK',fontSize=6,fillColor=TEAL))
    for name,(x,y) in nodes.items():
        d.add(Rect(x,y,137,49,fillColor=LIGHT,strokeColor=BLUE,rx=4,ry=4))
        d.add(String(x+7,y+30,name,fontName='CJK',fontSize=9,fillColor=BLUE))
        d.add(String(x+7,y+12,labels[name],fontName='CJK',fontSize=6,fillColor=BLUE))
    return d


def main():
    source=(ROOT/'doc/REPORT.md').read_text(encoding='utf-8-sig')
    student=json.loads((ROOT/'doc/student.json').read_text(encoding='utf-8'))
    pdfmetrics.registerFont(TTFont('CJK','C:/Windows/Fonts/msyh.ttc',subfontIndex=0))
    styles={name:ParagraphStyle(name,fontName='CJK',fontSize=size,leading=leading,
              textColor=BLUE if name in ('title','h1') else TEAL if name=='h2' else colors.black,
              wordWrap='CJK',spaceAfter=after)
            for name,size,leading,after in [('title',28,40,18),('h1',19,28,14),('h2',12,20,9),
                                           ('body',9.5,17,8),('cell',8.2,13,0)]}
    flow=[]
    def paragraph(value,style='body'):
        flow.append(Paragraph(escape(value).replace('\n','<br/>'),styles[style]))
    lines=source.splitlines(); i=0
    while i<len(lines):
        line=lines[i].strip()
        if not line:
            i+=1; continue
        if line=='---':
            flow.append(PageBreak()); i+=1; continue
        if line.startswith('```'):
            lang=line[3:]; block=[]; i+=1
            while i<len(lines) and not lines[i].strip().startswith('```'):
                block.append(lines[i]); i+=1
            if lang=='mermaid': flow.append(diagram('\n'.join(block)))
            else: paragraph('\n'.join(block))
            i+=1; continue
        if line.startswith('|'):
            rows=[]
            while i<len(lines) and lines[i].strip().startswith('|'):
                row=[v.strip() for v in lines[i].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-+:?',v) for v in row): rows.append(row)
                i+=1
            n=len(rows[0]); widths=([155,332] if n==2 else [120,155,212] if n==3 else [210,70,90,117])
            table=Table([[Paragraph(escape(v),styles['cell']) for v in row] for row in rows],
                        colWidths=widths,repeatRows=1,hAlign='LEFT')
            table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),LIGHT),('VALIGN',(0,0),(-1,-1),'TOP'),
                ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),
                ('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),
                ('LINEBELOW',(0,0),(-1,0),0.8,TEAL),
                ('LINEBELOW',(0,1),(-1,-1),0.3,colors.HexColor('#D5DFE5'))]))
            flow.extend([table,Spacer(1,10)]); continue
        if line.startswith('#'):
            paragraph(line.lstrip('#').strip(),'h2' if line.startswith('##') else 'h1'); i+=1; continue
        block=[lines[i]]; i+=1
        while i<len(lines) and lines[i].strip() and not lines[i].lstrip().startswith(('#','|','```')) and lines[i].strip()!='---':
            block.append(lines[i]); i+=1
        paragraph('\n'.join(block),'title' if block[0]=='Bookstore II' else 'body')
    def footer(canvas,doc):
        canvas.saveState(); canvas.setFont('CJK',8); canvas.setFillColor(BLUE)
        canvas.drawString(54,A4[1]-29,'BOOKSTORE II / PostgreSQL')
        canvas.setStrokeColor(TEAL); canvas.line(54,A4[1]-37,A4[0]-54,A4[1]-37)
        canvas.drawString(54,28,'当代数据管理系统 · 大作业二')
        canvas.drawRightString(A4[0]-54,28,f'{doc.page:02d}'); canvas.restoreState()
    SimpleDocTemplate(str(ROOT/'doc/REPORT.pdf'),pagesize=A4,leftMargin=54,rightMargin=54,
        topMargin=56,bottomMargin=48,title='Bookstore II 关系型数据库后端实现',
        author='、'.join(m['name'] for m in student['members'])).build(flow,onFirstPage=footer,onLaterPages=footer)
    print('Rendered edited doc/REPORT.md to doc/REPORT.pdf')


if __name__=='__main__':
    main()
