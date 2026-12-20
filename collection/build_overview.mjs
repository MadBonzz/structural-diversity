import fs from 'node:fs/promises';
import {Workbook,SpreadsheetFile} from '@oai/artifact-tool';
const data=JSON.parse(await fs.readFile(new URL('./output/coverage_for_workbook.json',import.meta.url),'utf8'));
const out=new URL('./output/',import.meta.url).pathname;
const wb=Workbook.create();
const specs=[
 ['Authors',data.authors,['language','author','register','unique_candidate_works','full_text_works','with_pre2022_evidence','metadata_only_works','has_30_full_texts','has_40_full_texts','has_30_dated_records','readiness','source_urls'],['Language','Author','Register','Candidate works','Full texts','Pre-2022 evidence','Metadata only','30 full texts','40 full texts','30 dated works','Review status','Source URLs']],
 ['Programmers',data.programmers,['account','profile_name','candidate_repositories','pre2022_history_verified','dominant_nonbot_at_least_80_percent','priority_candidates','working_feature_milestones_verified','profile_url'],['Account','Profile name','Candidate repos','Pre-2022 history','80% non-bot author','Priority candidates','Verified milestones','Profile URL']]
];
for(const [name,rows,keys,headers] of specs){
 const sheet=wb.worksheets.add(name);sheet.showGridLines=false;
 const values=[headers,...rows.map(r=>keys.map(k=>typeof r[k]==='boolean'?(r[k]?'Yes':'No'):(r[k]??'')))];
 sheet.getRangeByIndexes(0,0,values.length,headers.length).values=values;
 sheet.getRangeByIndexes(0,0,values.length,headers.length).format.font={name:'Arial',size:10};
 if(name==='Authors')for(let i=0;i<rows.length;i++){
   if(rows[i].language==='Chinese')sheet.getRangeByIndexes(i+1,1,1,1).format.font={name:'Noto Sans CJK SC',size:10};
 }
 sheet.getRangeByIndexes(0,0,1,headers.length).format={fill:'#233247',font:{name:'Arial',bold:true,color:'#FFFFFF',size:10},rowHeightPx:42,wrapText:true};
 sheet.getRangeByIndexes(1,0,values.length-1,headers.length).format.rowHeightPx=23;
 sheet.getRangeByIndexes(0,0,values.length,1).format.columnWidthPx=name==='Authors'?100:155;
 sheet.getRangeByIndexes(0,1,values.length,1).format.columnWidthPx=240;
 sheet.getRangeByIndexes(0,2,values.length,headers.length-2).format.columnWidthPx=125;
 if(name==='Authors'){
   sheet.getRangeByIndexes(0,2,values.length,1).format.columnWidthPx=160;
   sheet.getRangeByIndexes(0,10,values.length,1).format.columnWidthPx=370;
   sheet.getRangeByIndexes(0,11,values.length,1).format.columnWidthPx=650;
   sheet.getRangeByIndexes(0,3,values.length,3).format.columnWidthPx=155;
 } else sheet.getRangeByIndexes(0,7,values.length,1).format.columnWidthPx=330;
 if(name==='Programmers')sheet.getRangeByIndexes(0,2,values.length,5).format.columnWidthPx=165;
 const last=String.fromCharCode(64+headers.length);
 sheet.tables.add(`A1:${last}${values.length}`,true,name+'Coverage');
 sheet.freezePanes.freezeRows(1);sheet.freezePanes.freezeColumns(2);
}
wb.recalculate();
console.log((await wb.inspect({kind:'region',sheetId:'Authors',range:'A1:J5',maxChars:1500})).ndjson);
for(const [name] of specs){
 const png=await wb.render({sheetName:name,range:name==='Authors'?'A1:F12':'A1:G12',scale:1.5,format:'png'});
 await fs.writeFile(out+name.toLowerCase()+'-qa.png',new Uint8Array(await png.arrayBuffer()));
}
const fr=data.authors.findIndex(r=>r.language==='French')+2;
const frPng=await wb.render({sheetName:'Authors',range:`A${fr}:F${fr+19}`,scale:1.5,format:'png'});
await fs.writeFile(out+'french-qa.png',new Uint8Array(await frPng.arrayBuffer()));
await (await SpreadsheetFile.exportXlsx(wb)).save(out+'corpus_overview.xlsx');
console.log('saved corpus_overview.xlsx');
