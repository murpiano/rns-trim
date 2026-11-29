"""Read track tables exported by RNS-Trim without third-party spreadsheet packages."""
import base64
from datetime import datetime, timezone
from io import BytesIO
import json
import math
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

SS='urn:schemas-microsoft-com:office:spreadsheet'
X='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
MAX_FILE=10*1024*1024


def _xml(data):
    if b'<!DOCTYPE' in data.upper() or b'<!ENTITY' in data.upper():raise ValueError('Недопустимый формат XML.')
    try:return ET.fromstring(data)
    except ET.ParseError as exc:raise ValueError('Не удалось прочитать Excel-файл.') from exc


def _spreadsheetml(data):
    root=_xml(data);tables=root.findall('.//{%s}Worksheet/{%s}Table'%(SS,SS))
    if not tables:raise ValueError('Таблица трека не найдена.')
    rows=[]
    for row in (row for table in tables for row in table.findall('{%s}Row'%SS)):
        cells={};index=0
        for cell in row.findall('{%s}Cell'%SS):
            index=int(cell.get('{%s}Index'%SS,index+1));data=cell.find('{%s}Data'%SS)
            text=''.join(data.itertext()) if data is not None else ''
            cells[index]=(text,int(cell.get('{%s}MergeAcross'%SS,'0'))+1,cell.get('{%s}StyleID'%SS,''));index+=int(cell.get('{%s}MergeAcross'%SS,'0'))
        rows.append(cells)
    return rows


def _xlsx(data):
    try:
        with ZipFile(BytesIO(data)) as z:
            files=z.infolist()
            if sum(i.file_size for i in files)>80*1024*1024 or any(i.file_size>40*1024*1024 for i in files):raise ValueError('Excel-файл слишком велик.')
            names=set(z.namelist());sheets=sorted(name for name in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml',name))
            if not sheets:raise ValueError('Таблица трека не найдена.')
            shared=[]
            if 'xl/sharedStrings.xml' in names:
                strings=_xml(z.read('xl/sharedStrings.xml'))
                shared=[''.join(n.text or '' for n in item.iter('{%s}t'%X)) for item in strings.findall('{%s}si'%X)]
            suspect_styles=set()
            if 'xl/styles.xml' in names:
                styles=_xml(z.read('xl/styles.xml'));fills=styles.find('{%s}fills'%X);cell_styles=styles.find('{%s}cellXfs'%X)
                yellow=set()
                if fills is not None:
                    for i,fill in enumerate(fills):
                        if any((node.get('rgb') or '').upper().endswith('FFF0BF') for node in fill.iter('{%s}fgColor'%X)):yellow.add(i)
                if cell_styles is not None:
                    suspect_styles={i for i,style in enumerate(cell_styles) if int(style.get('fillId','0')) in yellow}
            rows=[]
            for sheet in sheets:
             root=_xml(z.read(sheet));merges={}
             for node in root.findall('.//{%s}mergeCell'%X):
                ref=node.get('ref','');m=re.fullmatch(r'([A-Z]+)(\d+):([A-Z]+)\d+',ref)
                if m:
                    def col(s):
                        n=0
                        for c in s:n=n*26+ord(c)-64
                        return n
                    merges[(int(m.group(2)),col(m.group(1)))]=col(m.group(3))-col(m.group(1))+1
             for row in root.findall('.//{%s}sheetData/{%s}row'%(X,X)):
                cells={};rn=int(row.get('r','0'))
                for cell in row.findall('{%s}c'%X):
                    m=re.match(r'([A-Z]+)',cell.get('r',''))
                    if not m:continue
                    idx=0
                    for ch in m.group(1):idx=idx*26+ord(ch)-64
                    value=cell.find('{%s}v'%X);text=value.text if value is not None and value.text is not None else ''.join(n.text or '' for n in cell.iter('{%s}t'%X))
                    if cell.get('t')=='s':
                        try:text=shared[int(text)]
                        except (ValueError,IndexError):raise ValueError('Повреждённая строка Excel.')
                    cells[idx]=(text,merges.get((rn,idx),1),'suspect' if int(cell.get('s','0')) in suspect_styles else '')
                rows.append(cells)
            return rows
    except (BadZipFile,KeyError) as exc:raise ValueError('Не удалось прочитать файл XLSX.') from exc


def _number(value):
    text=str(value or '').strip().replace(',','.').replace('−','-')
    if not text or text in ('—','-'):return None
    try:value=float(text)
    except ValueError as exc:raise ValueError('В таблице есть некорректное числовое значение.') from exc
    if not math.isfinite(value):raise ValueError('В таблице есть некорректное числовое значение.')
    return value


def _axis(cells,index,width,limit):
    vals=[cells.get(index+i,('',1,''))[0] for i in range(width)]
    if not any(str(x).strip() for x in vals):return None
    numbers=[_number(x) for x in vals]
    if any(x is None for x in numbers):raise ValueError('Координата заполнена не полностью.')
    sign=-1 if str(vals[0]).strip().startswith(('-', '−')) else 1
    n=abs(numbers[0])+sum(v/(60**i) for i,v in enumerate(numbers[1:],1))
    if n>limit or any(v<0 or v>=60 for v in numbers[1:]):raise ValueError('Координата вне допустимого диапазона.')
    return sign*n


def parse_track(encoded):
    try:data=base64.b64decode(encoded,validate=True)
    except Exception as exc:raise ValueError('Не удалось прочитать файл.') from exc
    if not data or len(data)>MAX_FILE:raise ValueError('Файл трека должен быть не больше 10 МБ.')
    rows=_xlsx(data) if data.startswith(b'PK\x03\x04') else _spreadsheetml(data)
    metadata={};header_index=None
    for i,row in enumerate(rows):
        for col,(text,_,_) in row.items():
            if text.startswith('Модель РНС (JSON): '):
                try:metadata['model']=json.loads(text.split(': ',1)[1])
                except ValueError:raise ValueError('Некорректная модель РНС в файле.')
            if 'Система координат:' in text:metadata['datum']='wgs84' if 'WGS' in text.upper() else 'sk42'
            if text.strip().upper() in ('СК ГНСС','СК РНС'):
                value=row.get(col+1,('',1,''))[0].upper()
                if value:metadata['gnss_datum' if 'ГНСС' in text.upper() else 'rns_datum']='wgs84' if 'WGS' in value else 'sk42'
        if any('гнсс' in value[0].lower() and 'широт' in value[0].lower() for value in row.values()):header_index=i;break
    if header_index is None:raise ValueError('Это не таблица трека, экспортированная приложением.')
    header=rows[header_index];axes={'lat':[],'lon':[]};lp=[];date_col=time_col=None
    for idx,(title,width,_) in sorted(header.items()):
        t=title.casefold().strip()
        if 'широт' in t:axes['lat'].append((idx,width))
        elif 'долгот' in t:axes['lon'].append((idx,width))
        elif 'лп' in t and 'гнсс' not in t and 'эталон' not in t:lp.append((idx,width,t))
        elif t=='дата':date_col=idx
        elif 'время' in t:time_col=idx
    if not axes['lat'] or not axes['lon'] or time_col is None:raise ValueError('В файле нет времени или координат ГНСС.')
    def merge_repeated(items):
        out=[]
        for idx,width in items:
            if out and width==1 and out[-1][1]<3 and idx==out[-1][0]+out[-1][1]:out[-1]=(out[-1][0],out[-1][1]+1)
            else:out.append((idx,width))
        return out
    axes={key:merge_repeated(value) for key,value in axes.items()}
    lpcols=[]
    for idx,width,title in lp:
        if width>=2:lpcols.extend((idx,idx+1))
        else:lpcols.append(idx)
    if len(lpcols)>4:lpcols=lpcols[:4]
    result=[];segment=1
    # Track exports have two header rows; legacy exports have only one.
    data_start=header_index+1
    if data_start<len(rows) and any(v[0].strip() in ('°','′','″',"'",'"','ЛП1','ЛП2') for v in rows[data_start].values()):data_start+=1
    for cells in rows[data_start:]:
        if not cells or not any(v[0].strip() for v in cells.values()):
            if result:segment+=1
            continue
        def val(idx):return cells.get(idx,('',1,''))[0] if idx else ''
        date,time=val(date_col).strip(),val(time_col).strip();utc=None
        if date and time:
            try:
                date_obj=datetime.strptime(date,'%d.%m.%Y').date() if '.' in date else datetime.fromisoformat(date).date()
                utc=datetime.fromisoformat(str(date_obj)+'T'+time).replace(tzinfo=timezone.utc).isoformat()
            except ValueError as exc:raise ValueError('Некорректные дата или время трека.') from exc
        elif time and 'T' in time:
            try:utc=datetime.fromisoformat(time.replace('Z','+00:00')).isoformat()
            except ValueError as exc:raise ValueError('Некорректное время трека.') from exc
        row={'utc':utc,'source_time':time or None,'segment':segment}
        for role,pos in (('gnss',0),('receiver',1),('rns2',2)):
            for axis,limit in (('lat',90),('lon',180)):
                if len(axes[axis])>pos:
                    idx,width=axes[axis][pos];row[role+'_'+axis]=_axis(cells,idx,width,limit)
        for field,idx in zip(('lp1','lp2','rns2_lp1','rns2_lp2'),lpcols):row[field]=_number(val(idx))
        if any('suspect' in value[2].lower() for value in cells.values()):row['import_suspect']=True
        if not any(row.get(k) is not None for k in ('gnss_lat','gnss_lon','receiver_lat','receiver_lon','rns2_lat','rns2_lon','lp1','lp2','rns2_lp1','rns2_lp2')):continue
        result.append(row)
        if len(result)>200000:raise ValueError('В файле больше 200 000 строк.')
    if not result:raise ValueError('В файле нет измерений трека.')
    return metadata,result
