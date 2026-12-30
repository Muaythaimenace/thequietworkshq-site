"""Reuse the site's translated menus on the one error document served by Pages."""
from html.parser import HTMLParser
import json
from pathlib import Path
import re

LANGS = ('es','pt','fr','de','id','ja')


class Labels(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.words = []
        self.feed(page.split('<body>',1)[1].split('<main',1)[0])
        self.feed('<footer'+page.split('<footer',1)[1].split('</footer>',1)[0]+'</footer>')
        self.close()

    def handle_starttag(self, tag, attrs):
        for attr, value in attrs:
            if attr in ('aria-label', 'placeholder', 'title', 'alt') and value:
                self.words.append((attr, value.strip()))

    def handle_data(self, text):
        if text.strip():
            self.words.append(('text', text))


def labels():
    original = Labels(Path('search/index.html').read_text('utf8')).words
    strings = {}
    messages = {}
    for lang in LANGS:
        page = Path(lang,'search/index.html').read_text('utf8')
        local = Labels(page).words
        if [k for k,v in local] != [k for k,v in original]:
            raise ValueError('Check menu order for '+lang)
        for (attr,key), (_,value) in zip(original,local):
            row = strings.setdefault((attr,key),{})
            if row.setdefault(lang,value) != value:
                raise ValueError('Ambiguous label '+key+' for '+lang)
        messages[lang] = json.loads(re.search(r'window\.QW_T=(.*?);</script>',page)[1])
    return dict(labels={a+':'+k:v for (a,k),v in strings.items() if any(w!=k for w in v.values())}, messages=messages)


def render(page):
    data = json.dumps(labels(),ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
    start = '<script id="error-labels" type="application/json">'
    a,b = page.split(start)
    return a+start+data+'</script>'+b.split('</script>',1)[1]


if __name__ == '__main__':
    path = Path('404.html')
    path.write_bytes(render(path.read_text('utf8')).encode())
