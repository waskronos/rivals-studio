const test=require('node:test'),assert=require('node:assert/strict');
const source=require('../electron/full-body-source.cjs');
const item='https://rivalsskins.com/item/123/adam-warlock-costume-infinity-watch/';
const image='https://rivalsskins.com/wp-content/uploads/marvel-assets/items/costume/35/full_body_infinity-watch.png';
test('matches hero and costume page, then verifies its in-game ID',()=>{
 assert.deepEqual(source.links(`<a href="${item}">Infinity Watch</a><a href="/item/456/adam-warlock-costume-magus/">Magus</a>`,'Adam Warlock','Infinity Watch'),[item]);
 assert.equal(source.hasId('<p>ID: <b>1046501</b></p>','1046501'),true);
 assert.equal(source.hasId('<p>ID: 1046502</p>','1046501'),false);
});
test('selects only images named for the outfit, including full-body variants',()=>{
 const html=`<img src="${image}"><img src="https://rivalsskins.com/wp-content/uploads/marvel-assets/items/costume/35/full_body_magus.png">`;
 assert.deepEqual(source.imageCandidates(html,'Infinity Watch'),[image]);
});
test('search validates the detail page ID before exposing images',async()=>{
 const fetcher=async url=>new Response(url.includes('?s=')?`<a href="${item}">Infinity Watch</a>`:`<div>ID: 1046501 <img src="${image}"></div>`,{headers:{'content-type':'text/html'}});
 assert.deepEqual((await source.find('Adam Warlock','Infinity Watch','1046501',fetcher)).images,[image]);
 assert.deepEqual((await source.find('Adam Warlock','Infinity Watch','1046502',fetcher)).images,[]);
});
