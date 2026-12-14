"""Summarize feature types and attribute coverage without exporting individual sites."""
import argparse
from collections import Counter,defaultdict
import csv
import re
import subprocess
import sys

# Many OSM keys are free text. Only enumerate categorical values. Report
# other keys as presence counts, never as names, addresses or identifiers.
FEATURES=frozenset("""
aeroway aerialway amenity barrier boundary building building:use craft emergency
geological healthcare highway historic industrial landuse leisure man_made
military natural office place power public_transport railway shop sport telecom
tourism utility water waterway route bridge tunnel surface entrance parking
""".split())
CATEGORY=re.compile(r'[a-z][a-z_0-9;-]{0,63}')


def inventory(lines):
    counts=Counter()
    attrs=defaultdict(Counter)
    totals=Counter()
    for line in lines:
        # In osmium OPL an unescaped space ends the tag field.
        text=line.partition(' T')[2].partition(' ')[0].strip()
        if not text:continue
        tags=dict(t.split('=',1) for t in text.split(',') if '=' in t)
        keys=tags.keys()
        totals.update(keys)
        for k in FEATURES.intersection(tags):
            value=tags[k] if CATEGORY.fullmatch(tags[k]) else '(other)'
            counts[k,value]+=1
            attrs[k,value].update(a for a in keys if a!=k)
    return counts,attrs,totals


def safe_key(key):
    # Keep an unusual key from becoming a formula in a spreadsheet.
    return key if key and key[0].isalnum() else "'"+key


def write_attributes(out,counts,attrs):
    rows=csv.writer(out,lineterminator='\n')
    rows.writerow(('Feature key','Value','OSM objects','Attribute key','Objects with attribute'))
    for k,v in sorted(counts):
        for a,n in attrs[k,v].most_common():
            rows.writerow((k,v,counts[k,v],safe_key(a),n))


def write_keys(out,totals):
    rows=csv.writer(out,lineterminator='\n')
    rows.writerow(('OSM key','OSM objects','Values summarized'))
    for key,n in totals.most_common():
        rows.writerow((safe_key(key),n,'yes' if key in FEATURES else 'no'))


def write(out,counts,attrs):
    rows=csv.writer(out,lineterminator='\n')
    rows.writerow(('Feature key','Value','OSM objects','Distinct co-tags','Most frequent co-tags (objects)'))
    for k,v in sorted(counts,key=lambda pair:(pair[0],-counts[pair],pair[1])):
        common=[(a,n) for a,n in attrs[k,v].most_common() if a and a[0].isalnum()][:12]
        rows.writerow((k,v,counts[k,v],len(attrs[k,v]),' | '.join(f'{a} ({n})' for a,n in common)))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('extract',help='Local OpenStreetMap PBF file')
    p.add_argument('--keys',help='Also write counts for all attribute keys to this CSV')
    p.add_argument('--attributes',help='Also write all co-tag counts by category to this CSV')
    args=p.parse_args()
    with subprocess.Popen(['osmium','cat','-f','opl','--',args.extract],stdout=subprocess.PIPE,text=True) as source:
        counts,attrs,totals=inventory(source.stdout)
        if source.wait():raise SystemExit('osmium failed')
    if args.keys:
        with open(args.keys,'w',encoding='utf-8',newline='') as out:write_keys(out,totals)
    if args.attributes:
        with open(args.attributes,'w',encoding='utf-8',newline='') as out:write_attributes(out,counts,attrs)
    write(sys.stdout,counts,attrs)
