'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
function load(language='en',saved=true){
 const root={dataset:{},style:{}},document={documentElement:root,readyState:'loading',addEventListener(){},querySelectorAll:()=>[],createTreeWalker:()=>({nextNode:()=>false})};
 const window={dispatchEvent(){}};window.parent=window;
 vm.runInNewContext(fs.readFileSync('web/preferences.js','utf8'),{window,document,localStorage:{getItem:()=>saved?JSON.stringify({language}):null,setItem(){}},NodeFilter:{SHOW_ELEMENT:1,SHOW_TEXT:4},CustomEvent:class{}});
 return window.InterfacePreferences;
}
test('English translates analysis labels, generated instrument columns and calculator prompts',()=>{
 const p=load();for(const source of ['Выберите трек.','Средняя Δ ЛП1, мкс','СКП общее, м','Demo RNS 2 · смещение по широте, м','Demo RNS ЛП1, мкс','Вставить координаты судна','Расчёт в месте судна','Погрешность прибора, мкс','Показывать название трека Baltic на карте','Базовые задержки ЛП1 / ЛП2: 10 / 10 мкс'])assert(!/[А-Яа-яЁё]/.test(p.t(source)),source);
 assert.equal(p.t('Demo RNS 2 · Δ ЛП1, мкс'),'Demo RNS 2 · Δ LOP1, µs');
 assert.equal(p.t('Мой маршрут · 5 точек'),'Мой маршрут · 5 points');
 assert.equal(p.t('Балтийский маршрут'),'Балтийский маршрут');
});
test('language switching restores source strings and preserves user names',()=>{
 const p=load('ru');assert.equal(p.t('Выберите трек'),'Выберите трек');
 p.apply({language:'en',theme:'light'});assert.equal(p.t('Выберите трек'),'Select a track');
 p.apply({language:'ru',theme:'light'});assert.equal(p.t('Выберите трек'),'Выберите трек');
});

test('track settings and dynamic validation messages are fully English',()=>{
 const p=load();
 for(const source of ['Цвет','Вид','Толщина','Сплошная','Штрих','Пунктир','Шаг записи','1 с','600 с','Строк: 361','Demo RNS ЛП, мкс','Подсвечивать подозрительные данные','Шаг записи уже записанного трека нельзя изменить.','Широта: градусы','Линия трека ГНСС на карте','Для таблицы будет выполнен пересчёт (WGS-84, градусы).','Координаты РНС не сошлись. Проверьте ЛП и настройки станций.','Остановите запись перед сменой сценария.']){
  assert(!/[А-Яа-яЁё]/.test(p.t(source)),source);
 }
 assert.equal(p.t('Линия трека Мой прибор на карте'),'Track line Мой прибор on map');
 assert.deepEqual(JSON.parse(JSON.stringify(p.get())),{language:'en',theme:'light'});
});

test('a fresh installation starts in English with a light theme',()=>{
 const p=load(undefined,false);
 assert.equal(p.get().language,'en');assert.equal(p.get().theme,'light');
});
test('parameterized backend errors translate without changing user data',()=>{
 const p=load();
 assert.equal(p.t('Строка 17: поправки квадрата A1 не числа.'),'Row 17: corrections for cell A1 are not numbers.');
 assert.equal(p.t('Сценарий «Испытание» уже существует.'),'Scenario “Испытание” already exists.');
 assert(!/[А-Яа-яЁё]/.test(p.t('Выберите систему координат РНС 2 в настройках. NMEA не определяет её автоматически.')));
});

test('message history translates event parameters and preserves object names',()=>{
 const p=load();
 const examples=[
  ['Скорость воспроизведения изменена: 1×.','Playback speed changed: 1×.'],
  ['Скорость воспроизведения изменена: 0,5×.','Playback speed changed: 0.5×.'],
  ['Параметры эмуляции изменены: скорость 12 уз, время 50×.','Emulation settings changed: speed 12 kn, time 50×.'],
  ['Точка «Test point» восстановлена.','Point “Test point” restored.'],
  ['Маршрут «Мой маршрут» изменён.','Route “Мой маршрут” updated.'],
  ['Слой создан.','Layer created.']
 ];
 for(const [source,expected] of examples)assert.equal(p.t(source),expected);
 p.apply({language:'ru',theme:'light'});
 for(const [source] of examples)assert.equal(p.t(source),source);
 p.apply({language:'en',theme:'light'});
 for(const [source,expected] of examples)assert.equal(p.t(source),expected);
});

test('calculator result announcements are translated after calculation',()=>{
 const p=load();
 for(const source of ['Геометрический фактор 1.214. Ожидаемая СКП места 36.364 метра.',
  'При СКО каждой ЛП 0.100 мкс и c = 299.530 м/мкс. Локальная оценка.',
  'Расстояние 100.000 м. Направление 180.000°'])assert(!/[А-Яа-яЁё]/.test(p.t(source)),source);
});

test('correction grids translate cell labels and preserve table names',()=>{
 const p=load();
 assert.equal(p.t('Текущий · Мои поправки · 4 кв. · 10 / 10 мкс'),'Current · Мои поправки · 4 cells · 10 / 10 µs');
 for(const source of ['ЛП1 = +0,12','Границы СК-42: 56–57°N; 11–12°E.','5700N01100E · достоверные · Ctrl+клик: открыть','Исходный выбранный файл поправок; квадрат 5700N01100E; наблюдений 142.\n5700N01100E: +0,12 мкс'])assert(!/[А-Яа-яЁё]/.test(p.t(source)),source);
});
