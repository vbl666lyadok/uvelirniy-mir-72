/* Adapter for a normalized FULL 1C snapshot, not a direct 1C/CommerceML client. */
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const {build}=require('../preview/variants.js');
function prepare(rows,mapping,products,details){
 if(!Array.isArray(rows)||!mapping||Array.isArray(mapping))throw new Error('Ожидаются массив позиций и таблица соответствий');
 const offers=rows.map(row=>{
  const modelId=Object.prototype.hasOwnProperty.call(mapping,row.id)?mapping[row.id]:null;
  if(typeof modelId!=='string'||!modelId)throw new Error('Нет подтверждённой модели для позиции '+row.id);
  return {...row,modelId};
 });
 build(products,details,offers); // Validate the complete batch before publication.
 return offers;
}
module.exports={prepare};
if(require.main===module){
 try {
  const [input,mapFile,output]=process.argv.slice(2);
  if(!input||!mapFile||!output)throw new Error('Использование: node integration/import-offers.cjs snapshot.json mapping.json output.js');
  const root=path.resolve(__dirname,'..'),context={window:{}};vm.createContext(context);
  for(const file of ['data.js','product-details.js'])vm.runInContext(fs.readFileSync(path.join(root,'preview',file),'utf8'),context);
  const offers=prepare(JSON.parse(fs.readFileSync(input,'utf8')),JSON.parse(fs.readFileSync(mapFile,'utf8')),context.window.UM_PRODUCTS,context.window.UM_PRODUCT_DETAILS);
  const target=path.resolve(output),temporary=target+'.tmp';
  fs.writeFileSync(temporary,'/* Validated normalized full snapshot. */\nwindow.UM_1C_OFFERS = '+JSON.stringify(offers,null,2)+';\n');
  fs.renameSync(temporary,target);
  console.log(JSON.stringify({offers:offers.length,models:new Set(offers.map(r=>r.modelId)).size,output:target}));
 }catch(error){console.error(error.message);process.exitCode=1;}
}
