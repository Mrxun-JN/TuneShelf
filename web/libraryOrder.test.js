import test from 'node:test'
import assert from 'node:assert/strict'
import {libraryRows} from './libraryOrder.js'

test('排序先看歌名，再看歌手，同名跨格式相邻',()=>{
 const files={'追 - 甲.mp3':{},'白天 - 甲.flac':{},'白 - 张.flac':{},'爱 - 乙.mp3':{},'白 - 安.mp3':{}}
 const rows=libraryRows(files)
 assert.deepEqual(rows.map(r=>r.name),['爱 - 乙.mp3','白 - 安.mp3','白 - 张.flac','白天 - 甲.flac','追 - 甲.mp3'])
 assert.deepEqual(rows.map(r=>r.titleCount),[1,2,2,1,1])
 assert.ok(rows.every(row=>!row.sameFileName&&!row.sameAudio))
 assert.deepEqual(files['白 - 张.flac'],{})
})

test('英文大小写和全角、数字顺序、歌名内分隔符及原有判重',()=>{
 const rows=libraryRows({'Song 10 - A.mp3':{},'SONG 2 - A.mp3':{},'Ｓｏｎｇ 2 - A.flac':{md5:'abc'},
  'Song 2 - Live - A.flac':{},'Another.mp3':{md5:'abc'}})
 assert.deepEqual(rows.map(r=>r.title),['another','song2','song2','song2-live','song10'])
 assert.equal(rows.filter(r=>r.sameAudio).length,2)
 assert.equal(rows.filter(r=>r.sameFileName).length,2)
 assert.deepEqual(rows.map(r=>r.titleCount),[1,2,2,1,1])
})
