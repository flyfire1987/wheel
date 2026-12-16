#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

BROKEN = 0


def broken(name, cond, detail=''):
    global BROKEN
    if cond:
        BROKEN += 1
        print('  [缺陷已证实] ' + name + ('  -> ' + detail if detail else ''))
    else:
        print('  [未证实] ' + name + ('  -> ' + detail if detail else ''))


import app as wheel

tmp = tempfile.mkdtemp()
wheel.CONFIG_PATH = os.path.join(tmp, 'configs.json')
wheel.BACKUP_PATH = os.path.join(tmp, 'configs.json.bak')

cfg = wheel.create_config(wheel.ConfigIn(name='审计临时'))

print('=== 1. /api/spin 请求模型把输出字段标成必填 -> 只传 config_id 报 422 ===')
try:
    wheel.spin(wheel.SpinResult(config_id=cfg['id']))
    ok = True
    err = ''
except Exception as e:
    ok = False
    err = type(e).__name__
broken('只传 config_id 无法调用 spin (text/index 是服务端输出却被要求必填)', not ok, 'err=' + err)
print('    SpinResult: config_id(必填) item_id(选填) text(必填) index(必填) angles(选填)')
print('    text/index 由服务端算出, 不该要求客户端传')

print('')
print('=== 2. 批量导入按换行分隔 ===')
raw = '苹果' + chr(10) + '香蕉' + chr(10) + '橘子'
res = wheel.bulk_items(cfg['id'], {'text': raw, 'separator': 'newline'})
broken('3 行文本没被切成 3 个关键词', len(res['added']) != 3, 'added=' + str(res['added']))

print('')
print('=== 3. 批量导入按逗号分隔 ===')
res2 = wheel.bulk_items(cfg['id'], {'text': '甲,乙,丙', 'separator': 'comma'})
broken('半角逗号分隔的 3 个词没被切开', len(res2['added']) != 3, 'added=' + str(res2['added']))

print('')
print('=== 4. 单条关键词超长时静默跳过 ===')
res3 = wheel.bulk_items(cfg['id'], {'text': 'x' * 50, 'separator': 'newline'})
broken('50 字关键词被静默跳过, 不抛异常', res3['added'] == [] and len(res3['skipped']) == 1, 'added=' + str(res3['added']))

print('')
print('=== 5. 全部 used 时 spin 静默回退到全量 ===')
cfg2 = wheel.create_config(wheel.ConfigIn(name='审计临时2'))
for t in ['甲', '乙', '丙']:
    wheel.add_item(cfg2['id'], wheel.ItemIn(text=t))
data = wheel._load()
for c in data['configs']:
    if c['id'] == cfg2['id']:
        for it in c['items']:
            it['used'] = True
wheel._save(data)
s = wheel.spin(wheel.SpinResult(config_id=cfg2['id'], text='', index=0))
broken('所有关键词都 used 时 spin 仍能抽中', s.get('item_id') is not None, 'spin=' + str(s))

print('')
print('=== 6. spin 返回的 index 与 items 顺序可能错位 ===')
cfg3 = wheel.create_config(wheel.ConfigIn(name='审计临时3'))
for t in ['一号', '二号', '三号']:
    wheel.add_item(cfg3['id'], wheel.ItemIn(text=t))
data = wheel._load()
for c in data['configs']:
    if c['id'] == cfg3['id']:
        c['items'][0]['used'] = True
wheel._save(data)
s3 = wheel.spin(wheel.SpinResult(config_id=cfg3['id'], text='', index=0))
items3 = [c for c in wheel._load()['configs'] if c['id'] == cfg3['id']][0]['items']
idx_ok = items3[s3['index']]['id'] == s3['item_id']
broken('spin 返回的 index 与 item_id 不一致', not idx_ok, 'index=' + str(s3['index']) + ' item_id=' + str(s3['item_id']))

print('')
print('=== 7. 前端 pick() 忽略服务端权重 ===')
html = open(os.path.join(HERE, 'static', 'index.html'), encoding='utf-8').read()
broken('前端从不读服务端返回的 weights, 加权抽取未生效', 'weights' not in html, 'index.html 未使用 weights')

print('')
print('=== 已证实缺陷数 = %d ===' % BROKEN)
sys.exit(1 if BROKEN else 0)
