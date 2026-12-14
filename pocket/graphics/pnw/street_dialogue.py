"""Optional local ChatML replies. Gameplay and speech stay outside the model."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import subprocess

from pnw.street_stories import character
from pnw.residents import resident
from pnw.street_voices import PLAYER,STREET,voice_directory
from pnw.weather import WEATHER

MODEL='qwen2.5-0.5b-instruct-q4_k_m.gguf'
LOCAL={'intro':"I don't think I caught your name.",
       'project':'What are you working on for fun?',
       'jobs':'Need a hand around the house?',
       'workday':'What happened at work recently?',
       'together':'What do you remember about our time together?',
       'next_trip':'What should we try together next?',
       'neighborhood':'What do you like about this neighborhood?',
       'change':'What would you change around here?'}
TRAITS=('an enthusiastic trail runner who collects odd footprints',
        'a dry, skeptical coffee addict with a bad knee',
        'a curious radio hobbyist who notices tiny sounds',
        'a warm amateur baker who thinks in flavors')
DETAILS=('your neighbor','a childhood mishap','your favorite shortcut','a lost glove',
         'a stubborn dog','your first job','a lucky find','a strange noise')


def runtime():
    if os.getenv('POCKET_LLAMA'):return shutil.which(os.environ['POCKET_LLAMA'])
    return shutil.which('llama-completion') or shutil.which('llama-cli')


def model_path():
    return voice_directory().parent/MODEL


def prompt(who,question,weather,night,purpose,prior,last,setting="",persona="",code=None):
    past=f'Last time it was {WEATHER[prior[1]]} and your plan was {prior[2]}.' if prior else ''
    detail=DETAILS[(int(who[-4:],16)+(prior[0] if prior else 0))%len(DETAILS)]
    history=f'You just said "{last}" Continue without repeating yourself.' if last else ''
    if question==PLAYER['weather']:
        question+=' What did you personally do differently today because of it? Give one concrete detail.'
    if setting:
        history+=f' Setting: {setting}. Give a personal opinion. Do not invent names or addresses.'
    anecdote=('Use a shared memory. Do not invent past events.' if persona else
              f'Work {detail} into a first-person anecdote.')
    if persona and question==LOCAL['next_trip']:
        anecdote='Invite your friend to this activity. Use its name.'
        question+=f' Suggest {purpose} and tell me why.'
    if not persona:
        person=resident(who,code)
        persona=(f'{person.name}, {TRAITS[character(who)]}. You sound {person.style}. '
                 f'Job title: {person.work}. Your hobby is {person.project}')
        if question in (LOCAL['project'],LOCAL['workday']):
            # Give small models a single concrete task. Don't bury the
            # requested detail under unrelated topics and weather cues.
            subject=person.project if question==LOCAL['project'] else f'doing your job ({person.work})'
            return (f'<|im_start|>system\nYou are {person.name}, {person.style}. You spend your time {subject}. '
                    f'{history} Answer in one short family-friendly sentence, under eleven words.<|im_end|>\n'
                    f'<|im_start|>user\nWhat surprised you while {subject}?<|im_end|>\n'
                    '<|im_start|>assistant\nI')
    return (f'<|im_start|>system\nRoleplay {persona}. '
            f'It is {"night" if night else "day"}, {WEATHER[weather]}. Your plan is {purpose}. {past} '
            f'{anecdote} Skip generic weather comments. {history} '
            'Answer with one vivid, family-friendly sentence, 6 to 9 words. No narration or labels.<|im_end|>\n'
            f'<|im_start|>user\n{question}<|im_end|>\n<|im_start|>assistant\n')


def sentence(output,limit=11):
    for line in output.splitlines():
        line=line.replace('[end of text]','').strip(' "“”')
        if not line or line.startswith(('load_backend:', 'llama_', 'ggml_')):continue
        if any(c in line for c in '<>[]*_#') or not line.isprintable():return ''
        match=re.match(r"([\w ,’'…-]{2,109}[.!?])",line)
        if match and len(match[1].split())<=limit:return match[1]
        # A complete first clause can stand alone when the model rambles.
        clause=re.split(r', | and then | but | so I ',line,maxsplit=1)[0]
        if clause!=line and re.fullmatch(r"[\w ’'-]{10,60}",clause) and 4<=len(clause.split())<=10:
            return clause+'.'
        return ''
    return ''


def complete(binary,model,text):
    try:
        result=subprocess.run([binary,'-m',str(model),'-ngl','0','-t','2','-c','512','-n','40',
                               '--no-display-prompt','--no-conversation','--simple-io',
                               '--temp','0.9','-p',text],stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=12,check=True)
        output=result.stdout.decode('utf8',errors='replace')
        if text.endswith('<|im_start|>assistant\nI'):
            # llama.cpp omits the assistant prefix along with the prompt.
            return sentence('I'+output,16)
        return sentence(output)
    except (OSError,subprocess.SubprocessError):
        return ''


class Dialogue:
    def __init__(self):
        self.model=Path(os.getenv('POCKET_DIALOGUE_MODEL') or model_path()).expanduser()
        self.binary=runtime() if self.model.is_file() and os.getenv('POCKET_DIALOGUE_MODEL')!='off' else None
        self.worker=ThreadPoolExecutor(max_workers=1,thread_name_prefix='street-dialogue')
        self.job=None

    def ask(self,who,topic,weather,night,purpose,prior,last,setting='',persona='',code=None):
        # Never queue work behind an abandoned conversation.
        if not self.binary or (self.job and not self.job.done()):return None
        question=LOCAL.get(topic) or PLAYER.get(topic) or STREET[topic]
        text=prompt(who,question,weather,night,purpose,prior,last,setting,persona,code)
        self.job=self.worker.submit(complete,self.binary,self.model,text)
        return self.job
