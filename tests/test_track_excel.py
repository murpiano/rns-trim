import base64, copy, json, unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from xml.sax.saxutils import escape
from calibration.geometry import DEFAULT_MODEL
from helper import opened


def track_xml(model=True):
    meta=('<Row><Cell><Data ss:Type="String">'+escape('Модель РНС (JSON): '+json.dumps(DEFAULT_MODEL,ensure_ascii=False))+'</Data></Cell></Row>') if model else ''
    def cell(index,value,merge=0):
        return f'<Cell ss:Index="{index}"'+(f' ss:MergeAcross="{merge}"' if merge else '')+f'><Data ss:Type="String">{escape(str(value))}</Data></Cell>'
    heads=[(1,'№',0),(2,'Дата',0),(3,'Время UTC',0),(4,'ГНСС широта',2),(7,'ГНСС долгота',2),(10,'Первый ЛП, мкс',1),(12,'Первый широта',2),(15,'Первый долгота',2),(18,'Второй ЛП, мкс',1),(20,'Второй широта',2),(23,'Второй долгота',2)]
    top='<Row>'+''.join(cell(*h) for h in heads)+'</Row>'
    bottom='<Row>'+''.join(cell(i,'°') for i in (4,7,12,15,20,23))+'</Row>'
    vals=[1,'01.01.2026','12:34:56',10,30,0,20,15,0,101,202,10,30,3,20,15,6,303,404,10,30,9,20,15,12]
    data='<Row>'+''.join(cell(i,v) for i,v in enumerate(vals,1))+'</Row>'
    return ('<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet ss:Name="Трек"><Table>'+meta+'<Row>'+cell(1,'Система координат: СК-42')+'</Row>'+top+bottom+data+'</Table></Worksheet></Workbook>').encode()

class ExcelTrackImportTests(unittest.TestCase):
    def setUp(self):self.tmp=TemporaryDirectory();self.app=opened(Path(self.tmp.name))
    def tearDown(self):self.app.capture.stop();self.tmp.cleanup()
    def do_import(self,model=True):return self.app.api('/api/track/import',{'name':'Тест','content':base64.b64encode(track_xml(model)).decode()})
    def test_track_import_persists_both_receivers_and_analysis(self):
        imported=self.do_import();self.assertFalse(imported['model_missing']);self.assertEqual(imported['count'],1)
        paths=self.app.api('/api/map-workspace')['paths'];self.assertEqual(paths[-1]['session'],imported['session'])
        rows=self.app.workflow.track_rows(imported['session'])['rows'];row=rows[0]
        self.assertEqual(row['utc'],'2026-01-01T12:34:56+00:00');self.assertAlmostEqual(row['gnss_lat'],10.5)
        self.assertAlmostEqual(row['receiver_lat'],10.5+3/3600);self.assertAlmostEqual(row['rns2_lat'],10.5+9/3600)
        self.assertEqual((row['lp1'],row['lp2'],row['rns2_lp1'],row['rns2_lp2']),(101,202,303,404))
        result=self.app.api('/api/processing/track-analysis',{'recording':imported['session']})
        self.assertEqual(result['model'],DEFAULT_MODEL);self.assertEqual(result['summary']['rns2_delta1']['count'],1)
        self.assertEqual(result['summary']['rns2_mean_vector']['count'],1)
    def test_track_description_is_restored(self):
        data = track_xml().replace(b'<Worksheet', '<Worksheet'.encode(), 1).replace(b'<Table>', '<Table><Row><Cell><Data ss:Type="String">Описание трека: проверка</Data></Cell></Row>'.encode(), 1)
        imported = self.app.api('/api/track/import', {'name': 'Тест', 'content': base64.b64encode(data).decode()})
        path = next(p for p in self.app.api('/api/map-workspace')['paths'] if p['id'] == imported['id'])
        self.assertEqual(path['description'], 'проверка')

    def test_old_excel_without_model_does_not_invent_reference_values(self):
        imported=self.do_import(False);self.assertTrue(imported['model_missing'])
        result=self.app.api('/api/processing/track-analysis',{'recording':imported['session']})
        self.assertTrue(result['model_missing']);self.assertIsNone(result['rows'][0].get('ref1'))
        self.assertIsNone(result['rows'][0].get('rns2_delta1'));self.assertIsNotNone(result['rows'][0]['rns2_distance'])
    def test_import_track_larger_than_ten_megabytes(self):
        data = track_xml() + b' ' * (10 * 1024 * 1024)
        imported = self.app.api('/api/track/import', {'name': 'Большой трек', 'content': base64.b64encode(data).decode()})
        self.assertEqual(imported['count'], 1)
        self.assertEqual(self.app.workflow.track_rows(imported['session'])['rows'][0]['rns2_lp1'], 303)

    def test_rejects_invalid_excel_without_saving_recording(self):
        with self.assertRaises(ValueError):self.app.api('/api/track/import',{'name':'bad','content':base64.b64encode(b'<bad/>').decode()})
        self.assertEqual(self.app.workflow.recordings(),[])

class XlsxTrackTests(unittest.TestCase):
    def test_xlsx_saved_from_track_table(self):
        from io import BytesIO
        from xml.etree import ElementTree as ET
        from zipfile import ZipFile
        from calibration.track_excel import SS, X, parse_track
        source=ET.fromstring(track_xml());sheet=ET.Element('{%s}worksheet'%X);body=ET.SubElement(sheet,'{%s}sheetData'%X);merges=[]
        for row_number,row in enumerate(source.findall('.//{%s}Row'%SS),1):
            out=ET.SubElement(body,'{%s}row'%X,{'r':str(row_number)});index=0
            for cell in row.findall('{%s}Cell'%SS):
                index=int(cell.get('{%s}Index'%SS,index+1));letters='';n=index
                while n:n,remainder=divmod(n-1,26);letters=chr(65+remainder)+letters
                outcell=ET.SubElement(out,'{%s}c'%X,{'r':letters+str(row_number),'t':'inlineStr'});inline=ET.SubElement(outcell,'{%s}is'%X);text=ET.SubElement(inline,'{%s}t'%X)
                data=cell.find('{%s}Data'%SS);text.text=''.join(data.itertext()) if data is not None else ''
                width=int(cell.get('{%s}MergeAcross'%SS,'0'))
                if width:
                    end='';n=index+width
                    while n:n,remainder=divmod(n-1,26);end=chr(65+remainder)+end
                    merges.append(letters+str(row_number)+':'+end+str(row_number));index+=width
        group=ET.SubElement(sheet,'{%s}mergeCells'%X)
        for ref in merges:ET.SubElement(group,'{%s}mergeCell'%X,{'ref':ref})
        archive=BytesIO()
        with ZipFile(archive,'w') as z:z.writestr('xl/worksheets/sheet1.xml',ET.tostring(sheet))
        metadata,rows=parse_track(base64.b64encode(archive.getvalue()).decode())
        self.assertEqual(metadata['model'],DEFAULT_MODEL);self.assertEqual(rows[0]['rns2_lp1'],303)
