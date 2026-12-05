"""Correction tables carried as spreadsheets.

The grid of corrections is produced once, away from the ship, and then lives as
a file: the same file that goes to the printer goes into the program. This
module is the two ends of that file — writing one out of measured squares, and
reading one back. Nothing here computes a correction; it only moves them.

The reader is deliberately forgiving about where the table starts and how the
columns are headed, because the file may have been opened, re-saved or lightly
edited in a spreadsheet editor between the two ends. It is not forgiving about
the values: a square name that does not read, or a line of position that is not
a number, stops the import rather than silently dropping a row.
"""
from calibration.track_excel import _spreadsheetml, _xlsx
from calibration.geometry import number

# What the writer puts in the header, and the first thing the reader looks for.
CELL_HEADER = 'Квадрат'
DELAY_HEADER = 'Задержка станции'
SHEET = 'Поправки'


def _rows(data):
    """Cell text by row, from either spreadsheet dialect the program writes."""
    if data.startswith(b'PK\x03\x04'):
        table = _xlsx(data)
    else:
        table = _spreadsheetml(data)
    rows = []
    for cells in table:
        if not cells:
            rows.append([])
            continue
        width = max(cells)
        rows.append([str(cells.get(i, ('', 1, ''))[0]).strip() for i in range(1, width + 1)])
    return rows


def write(name, delay1, delay2, cells):
    """A correction table as SpreadsheetML, the dialect the program exports."""
    def escape(value):
        return (str(value).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))

    def cell(value):
        kind = 'Number' if isinstance(value, (int, float)) and not isinstance(value, bool) else 'String'
        return f'<Cell><Data ss:Type="{kind}">{escape(value)}</Data></Cell>'

    def row(values):
        return '<Row>' + ''.join(cell(value) for value in values) + '</Row>'

    body = [row([name]),
            row([f'{DELAY_HEADER} ЛП1, мкс', number(delay1), f'{DELAY_HEADER} ЛП2, мкс', number(delay2)]),
            row([CELL_HEADER, 'ЛП1, мкс', 'ЛП2, мкс', 'Пар', 'Достоверные'])]
    for item in cells:
        body.append(row([item['cell'], number(item['lp1']) if item.get('lp1') is not None else '', number(item['lp2']) if item.get('lp2') is not None else '', int(item.get('count') or 0), 1 if item.get('reliable', True) else 0]))
    return ('<?xml version="1.0" encoding="UTF-8"?><?mso-application progid="Excel.Sheet"?>'
            '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"'
            ' xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
            f'<Worksheet ss:Name="{SHEET}"><Table>' + ''.join(body) + '</Table></Worksheet></Workbook>')


def read(data, corner):
    """Name, station delays and squares of a correction file.

    `corner` is the grid's own reader of a square name; it raises when a name
    does not belong to this lattice — unreadable, or not on its step — which is
    what keeps another program's idea of a square out of the layer. Its message
    is passed through with the line number, because it says what is wrong.
    """
    rows = _rows(data)
    head = next((i for i, cells in enumerate(rows) if cells and cells[0] == CELL_HEADER), None)
    if head is None:
        raise ValueError(f'В файле нет таблицы поправок: не найден столбец «{CELL_HEADER}».')
    name = next((cells[0] for cells in rows[:head] if cells and cells[0] and not cells[0].startswith(DELAY_HEADER)), '')
    delays = []
    for cells in rows[:head]:
        for index, text in enumerate(cells):
            if text.startswith(DELAY_HEADER) and index + 1 < len(cells):
                delays.append(number(cells[index + 1]))
    if len(delays) != 2:
        raise ValueError(f'В файле нет задержек станций: строка «{DELAY_HEADER} ЛП1, мкс», значение, то же по ЛП2.')
    cells = []
    seen = set()
    for line, values in enumerate(rows[head + 1:], start=head + 2):
        if not values or not values[0]:
            continue
        key = values[0]
        if len(values) < 3 or (values[1] == '' and values[2] == ''):
            raise ValueError(f'Строка {line}: у квадрата {key} нет обеих поправок.')
        try:
            corner(key)
        except ValueError as error:
            raise ValueError(f'Строка {line}: {error}')
        if key in seen:
            raise ValueError(f'Строка {line}: квадрат {key} встречается дважды.')
        seen.add(key)
        try:
            lp1, lp2 = (number(v) if v else None for v in values[1:3])
        except ValueError:
            raise ValueError(f'Строка {line}: поправки квадрата {key} не числа.')
        count = 0
        if len(values) > 3 and values[3]:
            try:
                count = int(number(values[3]))
            except ValueError:
                count = 0
        reliability = next((i for i, title in enumerate(rows[head]) if title == 'Достоверные'), None)
        reliable = True if reliability is None else len(values) > reliability and values[reliability] == '1'
        cells.append({'cell': key, 'lp1': lp1, 'lp2': lp2, 'count': count, 'reliable': reliable})
    if not cells:
        raise ValueError('В файле нет ни одного квадрата с поправками.')
    return {'name': name, 'delay1': delays[0], 'delay2': delays[1], 'cells': cells}
