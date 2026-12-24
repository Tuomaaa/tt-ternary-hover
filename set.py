"""Change values in src/config.json."""
import json
import sys
c = json.load(open('src/config.json'))
c.update(json.loads(sys.argv[1]))
json.dump(c,open('src/config.json','w'),indent=2)
