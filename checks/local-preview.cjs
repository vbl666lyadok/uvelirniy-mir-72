const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const script = fs.readFileSync('preview/local-preview.js', 'utf8');
function run(protocol, pathname, search='', hash='') {
  const navigations=[];
  vm.runInNewContext(script, {window:{location:{protocol,pathname,search,hash,replace:url=>navigations.push(url)}}});
  return navigations;
}
assert.deepEqual(run('file:', '/project/preview/account.html'), ['http://127.0.0.1:8767/account.html']);
assert.deepEqual(run('file:', '/project/preview/product.html','?id=model-test','#product-sizing'), ['http://127.0.0.1:8767/product.html?id=model-test#product-sizing']);
assert.deepEqual(run('file:', '/project/preview/account.html','?next=%2Fcatalog.html','#favorites'), ['http://127.0.0.1:8767/account.html?next=%2Fcatalog.html#favorites']);
assert.deepEqual(run('http:', '/account.html'), []);
assert.deepEqual(run('https:', '/account.html'), []);
for (const page of ['index','account','wishlist','catalog','product','privacy']) {
 const html=fs.readFileSync('preview/'+page+'.html','utf8');
 assert.ok(html.indexOf('src="local-preview.js')<html.indexOf('src="account-client.js'));
}
console.log('File preview redirects to HTTP; paths/query/hash preserved; hosted pages unchanged: OK');
