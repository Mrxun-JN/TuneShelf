const collator=new Intl.Collator('zh-CN-u-co-pinyin',{numeric:true,sensitivity:'base',ignorePunctuation:true})

// Keep distinct keys contiguous even when the collator ignores punctuation or accents.
function compare(a,b){
 return collator.compare(a,b)||(a<b?-1:a>b?1:0)
}

export function libraryRows(files={}){
 const titles=new Map(),stems=new Map(),hashes=new Map()
 const count=(map,key)=>map.set(key,(map.get(key)||0)+1)
 const rows=Object.entries(files).map(([name,file])=>{
  const base=name.replace(/\.[^.]+$/,'').normalize('NFKC').toLowerCase()
  // Titles can contain " - " too. Only the final separator precedes the artist.
  const split=base.lastIndexOf(' - ')
  const title=(split<0?base:base.slice(0,split)).replace(/\s+/g,'')
  const stem=base.replace(/\s+/g,'')
  count(titles,title)
  count(stems,stem)
  if(file.md5)count(hashes,file.md5)
  return {...file,name,title,stem}
 })
 for(const row of rows){
  row.titleCount=titles.get(row.title)
  row.sameAudio=hashes.get(row.md5)>1
  row.sameFileName=stems.get(row.stem)>1
 }
 return rows.sort((a,b)=>compare(a.title,b.title)||compare(a.stem,b.stem)||compare(a.name,b.name))
}
