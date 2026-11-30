#!/usr/bin/env node
'use strict';
// 只读回归：执行真实阅读器命名函数，不复制一份替代实现。
// 输入 tools/rdr2_script_viewer_shell.html；输出断言PASS；不写文件。
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const shell = fs.readFileSync(path.join(__dirname, 'rdr2_script_viewer_shell.html'), 'utf8');
const start = shell.indexOf('let RENAME={}');
const end = shell.indexOf('function rowHtml(', start);
assert(start >= 0 && end > start, '真实命名实现必须可定位');
const ctx = vm.createContext({assert, console,
  DATA: {names: {vars: {iLocal_1: '事件阶段'}, funcs: {func_1: '核对任务人物'}, scopes: [
    {from: 2, to: 8, vars: {iVar0: '本帧目标人物'}},
    {from: 2, to: 8, vars: {iParam0: '保持任务的人物'}, notes: {iParam0: '输入人物'}},
    {from: 9, to: 14, vars: {iParam0: '地图标记对象'}}
  ]}, meta: {vars: {iLocal_1: {l: '事件阶段'}, sLocal_2: {l: '演出容器数据'}},
    funcs: {func_1: {v: '一个摘要'}, func_2: {h: '系统读取字段', v: '读取这个字段'}}}},
  ROWS: ['void func_1(int iParam0)', 'int iVar0;', 'iVar0 = iParam0;',
         'void func_2(int iParam0)', 'TASK::X(iParam0);'],
  FUNC: {func_1: 2, func_2: 9}
});
const hoverStart = shell.indexOf('function metaOf()');
const hoverEnd = shell.indexOf('function showTip(', hoverStart);
assert(hoverStart >= 0 && hoverEnd > hoverStart, '真实悬浮实现必须可定位');
vm.runInContext(shell.slice(shell.indexOf('function esc(t)'), start) + shell.slice(start, end)
  + shell.slice(hoverStart, hoverEnd) + `
  buildRename();
  RENAMED=true;
  assert.equal(aliasAt('iParam0',6), '保持任务的人物');
  assert.equal(aliasAt('iParam0',12), '地图标记对象');
  assert.equal(aliasAt('iParam0',99), '待核_iParam0');
  assert.equal(aliasAt('iVar0',6), '本帧目标人物');
  assert.equal(aliasAt('iVar0',12), '待核_iVar0');
  assert.equal(renameText('任务对象 iParam0',6), '任务对象 保持任务的人物');
  assert.equal(renameText('任务对象 iParam0',12), '任务对象 地图标记对象');
  assert.equal(aliasOf('func_1'), '核对任务人物');
  assert.equal(aliasOf('func_2'), '待定函数_2');
  assert.equal(aliasOf('sLocal_2'), '待核_sLocal_2');
  assert.equal(autoVar('演出等待标志'), '');
  assert.equal(autoVar('事件点坐标：诊所'), '事件点坐标');
  RENAMED=false;
  assert.equal(aliasAt('iParam0',6), 'iParam0');
  assert.equal(renameText('iParam0',6), 'iParam0');
  DATA.names.fields={'script::sLocal_2.f_3':{alias:'医生当前注视人物',note:'玩家/伤者动态切换'}};
  RENAMED=true;
  assert.equal(aliasAt('sLocal_2.f_3',6),'医生当前注视人物');
  assert.equal(aliasAt('sLocal_2.f_9',6),'待核_sLocal_2.f_9');
  RENAMED=false;
  DATA.names.notes={iVar0:'只允许主线程使用的说明'};
  const variable=(name,line)=>({dataset:{v:name},textContent:name,closest:()=>({dataset:{ln:line}})});
  let tooltip=tipHtml(variable('iVar0',12));
  assert.match(tooltip,/待核/);
  assert(!tooltip.includes('只允许主线程使用的说明'));
  assert(!tooltip.includes('当前行段人工命名'));
  tooltip=tipHtml(variable('iParam0',99));
  assert.match(tooltip,/待核/);
  assert.match(tipHtml(variable('iParam0',6)),/输入人物/);
  DATA.meta.funcs.func_2={v:'伪造的自动解释',a:1,p:['未经核实的参数']};
  tooltip=tipHtml({dataset:{f:'func_2'},textContent:'func_2'});
  assert.match(tooltip,/待核/);
  assert(!tooltip.includes('伪造的自动解释'));
  assert(!tooltip.includes('未经核实的参数'));
  DATA.names.fields['func_1::iParam0.f_3']={alias:'反应检测阶段',note:'按函数隔离'};
  DATA.names.fields['script::sLocal_2[].f_3']={alias:'人物声线',note:'数组字段族，不是容器'};
  RENAMED=true;
  assert(hi('iParam0->f_3',6).includes('data-v="iParam0.f_3"'));
  assert(hi('iParam0->f_3',6).includes('反应检测阶段'));
  assert(hi('sLocal_2[0 /*32*/].f_3',6).includes('人物声线[0]'));
  assert(hi('sLocal_2[iVar0 /*32*/].f_3',6).includes('人物声线[iVar0]'));
  assert.equal(renameText('iParam0->f_3',6),'反应检测阶段');
  assert.equal(renameText('sLocal_2[0 /*32*/].f_3',6),'人物声线[0]');
  assert(!hi('"<if iParam0 func_1 >"',6).includes('class="vr"'));
  assert(!hi('// iParam0 func_1 if',6).includes('class="fl"'));
  RENAMED=false;
  assert(hi('iParam0->f_3',6).includes('iParam0-&gt;f_3'));
  DATA.names.vars.iLocal_1={alias:'对象格式的事件阶段'};
  DATA.names.funcs.func_1={name:'对象格式的核对人物'};
  DATA.names.funcs.func_2={alias:'待定函数_2'};
  DATA.names.scopes[1].vars.iParam0={alias:'对象格式的人物输入'};
  DATA.names.fields['func_1::iParam0.f_9']={alias:'待核_iParam0.f_9',note:'待核：值域没有证据'};
  buildRename();RENAMED=true;
  assert.equal(aliasOf('iLocal_1'),'对象格式的事件阶段');
  assert.equal(aliasOf('func_1'),'对象格式的核对人物');
  assert.equal(aliasAt('iParam0',6),'对象格式的人物输入');
  assert(hi('iLocal_1 = iParam0;',6).includes('对象格式的人物输入'));
  assert(!tipHtml(variable('iParam0.f_9',6)).includes('人工字段说明'));
  assert.match(tipHtml(variable('iParam0.f_9',6)),/待核/);
  assert(!tipHtml({dataset:{f:'func_2'},textContent:'func_2'}).includes('人工命名（源码证据见下）'));
  console.log('PASS reader naming/hover/tokenization: 40 assertions (real shell implementation)');
`, ctx);
