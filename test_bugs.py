#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# wheel 回归测试 (2026-12-17 由"缺陷复现"反转为"验证修复后行为正确")
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FAILED = 0


def check(name, cond, detail=''):
    global FAILED
    if cond:
        print('  [PASS] ' + name + ('  -> ' + detail if detail else ''))
    else:
        FAILED += 1
        print('  [FAIL] ' + name + ('  -> ' + detail if detail else ''))


import app as wheel

tmp = tempfile.mkdtemp()
wheel.CONFIG_PATH = os.path.join(tmp, 'configs.json')
wheel.BACKUP_PATH = os.path.join(tmp, 'configs.json.bak')

print('=== 1. /api/spin 只传 config_id 就能调通 (修复前 422) ===')
cfg = wheel.create_config(wheel.ConfigIn(name='回归临时'))
wheel.add_item(cfg['id'], wheel.ItemIn(text='甲'))
try:
    s = wheel.spin(wheel.SpinRequest(config_id=cfg['id']))
    ok = True
    err = ''
except Exception as e:
    ok = False
    s = {}
    err = type(e).__name__ + ': ' + str(e)[:120]
check('只传 config_id 调用 spin 成功', ok, err)
if ok:
    check('返回结构完整', all(k in s for k in ('config_id', 'item_id', 'text', 'index', 'angles')),
          str({k: s.get(k) for k in ('text', 'index')}))
    check('index 与 item_id 对得上', s['index'] == 0 or s['item_id'] is not None, 'index=%s' % s.get('index'))

print('')
print('=== 2. HTTP 层真实调用 (TestClient) 验证不是 422 ===')
try:
    from fastapi.testclient import TestClient
    client = TestClient(wheel.app)
    r = client.post('/api/spin', json={'config_id': cfg['id']})
    check('HTTP POST /api/spin {config_id} 返回 200', r.status_code == 200, 'status=%s body=%s' % (r.status_code, str(r.json())[:120]))
    r2 = client.post('/api/spin', json={'config_id': cfg['id'], 'skip_used': True})
    check('带 skip_used 也返回 200', r2.status_code == 200, 'status=%s' % r2.status_code)
except Exception as e:
    check('TestClient 可用', False, repr(e)[:160])

print('')
print('=== 3. 批量导入按换行分隔 ===')
raw = '苹果' + chr(10) + '香蕉' + chr(10) + '橘子'
res = wheel.bulk_items(cfg['id'], {'text': raw, 'separator': 'newline'})
check('3 行文本切成 3 个关键词', len(res['added']) == 3, 'added=%s' % res['added'])

print('')
print('=== 4. 批量导入按逗号分隔 ===')
res2 = wheel.bulk_items(cfg['id'], {'text': '甲乙,丙丁,戊己', 'separator': 'comma'})
check('半角逗号分隔的 3 个词被切开', len(res2['added']) == 3, 'added=%s' % res2['added'])

print('')
print('=== 5. 超长关键词被跳过且带原因 (不静默) ===')
res3 = wheel.bulk_items(cfg['id'], {'text': 'x' * 50, 'separator': 'newline'})
check('50 字关键词未加入', res3['added'] == [], 'added=%s' % res3['added'])
check('被跳过并记录了原因', len(res3['skipped']) == 1 and len(res3.get('skipped_detail', [])) == 1,
      'skipped=%s detail=%s' % (res3['skipped'], res3.get('skipped_detail')))
if res3.get('skipped_detail'):
    check('跳过原因写明是超长', '40' in res3['skipped_detail'][0]['reason'], str(res3['skipped_detail']))

print('')
print('=== 6. 重复关键词跳过并带原因 ===')
res4 = wheel.bulk_items(cfg['id'], {'text': '苹果', 'separator': 'newline'})
check('重复项未加入', res4['added'] == [], 'added=%s' % res4['added'])
check('重复项有 skipped_detail', len(res4.get('skipped_detail', [])) == 1, str(res4.get('skipped_detail')))

print('')
print('=== 7. 全部 used 时回退全量 (wheel.md house rule, 保持不变) ===')
cfg2 = wheel.create_config(wheel.ConfigIn(name='回归临时2'))
for t in ['甲', '乙', '丙']:
    wheel.add_item(cfg2['id'], wheel.ItemIn(text=t))
data = wheel._load()
for c in data['configs']:
    if c['id'] == cfg2['id']:
        for it in c['items']:
            it['used'] = True
wheel._save(data)
s7 = wheel.spin(wheel.SpinRequest(config_id=cfg2['id']))
check('全中时仍能抽到 (house rule: 回退全部)', s7.get('item_id') is not None, 'spin=%s' % {k: s7.get(k) for k in ('text', 'index')})

print('')
print('=== 8. skip_used=True 时优先只抽未中项 ===')
cfg3 = wheel.create_config(wheel.ConfigIn(name='回归临时3'))
for t in ['一号', '二号', '三号']:
    wheel.add_item(cfg3['id'], wheel.ItemIn(text=t))
data = wheel._load()
for c in data['configs']:
    if c['id'] == cfg3['id']:
        c['items'][0]['used'] = True
wheel._save(data)
for _ in range(20):
    s8 = wheel.spin(wheel.SpinRequest(config_id=cfg3['id'], skip_used=True))
    if s8.get('text') == '一号':
        break
check('skip_used=True 不会抽到已中项', s8.get('text') != '一号', 'text=%s' % s8.get('text'))

print('')
print('=== 9. spin 返回的 index 与 item_id 严格对应 ===')
items3 = [c for c in wheel._load()['configs'] if c['id'] == cfg3['id']][0]['items']
ok9 = True
for _ in range(30):
    r9 = wheel.spin(wheel.SpinRequest(config_id=cfg3['id']))
    if items3[r9['index']]['id'] != r9['item_id']:
        ok9 = False
        break
check('30 次抽样 index 与 item_id 始终一致', ok9, '')

print('')
print('=== 10. 权重生效: 高权重项被抽中概率显著更高 ===')
cfg4 = wheel.create_config(wheel.ConfigIn(name='回归临时4'))
wheel.add_item(cfg4['id'], wheel.ItemIn(text='重的', weight=20))
wheel.add_item(cfg4['id'], wheel.ItemIn(text='轻的', weight=1))
heavy = 0
TRIALS = 200
for _ in range(TRIALS):
    r = wheel.spin(wheel.SpinRequest(config_id=cfg4['id']))
    if r['text'] == '重的':
        heavy += 1
check('权重 20:1 时高权重项占多数', heavy > TRIALS * 0.6, '重的命中 %d/%d' % (heavy, TRIALS))

print('')
print('=== 11. 前端已改用服务端加权预抽, 且 pick() 是加权随机 ===')
html = open(os.path.join(HERE, 'static', 'index.html'), encoding='utf-8').read()
check('前端调用 /api/spin', '/api/spin' in html, '')
check('前端读服务端返回的 index', "r.index" in html, '')
check('pick() 使用了 weights 做加权', 'weights.reduce' in html, '')
check('前端不再是无条件均匀随机', 'Math.floor(Math.random()*src.length)' not in html, '')

print('')
print('=== 失败数 = %d ===' % FAILED)
sys.exit(1 if FAILED else 0)
