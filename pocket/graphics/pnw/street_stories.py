"""Character-specific spoken branches, shared by recorded and synthesized voices."""
from pnw.street_memory import Reply

# The same pedestrian keeps a point of view across visits. A second story
# unlocks on the next encounter, so a question has a finite end.
STORIES=(
    (('tracks','mud'),('boots','laces')),
    (('fake','zipper'),('prank','stilts')),
    (('howl','train'),('static','rhythm')),
    (('pie','pan'),('picnic','note')),
)
GREETINGS=(
    ("Hey, fellow explorer!", "Back on the trail?", "Find any tracks yet?"),
    ("Oh, hey. What's up?", "Well, well. You're back.", "You again? I'm starting to worry."),
    ("Hey, you hear that?", "Hey, good timing.", "There you are. Listen to this."),
    ("Hi there, hungry?", "Oh, my favorite visitor!", "Back for seconds?"),
)
OUTLOOK=(
    ("Perfect hiking weather.", "Fresh air beats a warm bed.", "Boots on. Out the door."),
    ("Ask me after my second coffee.", "My knee says it'll change.", "I give it ten minutes."),
    ("Listen to the wind for a second.", "The birds went quiet.", "Great day to stay in and tune the dial."),
    ("Good excuse to bake a pie.", "Is it picnic season yet?", "I packed soup, just in case."),
)


def character(who):
    return int(who[:8],16)%len(STORIES)


def greeting(memory,who,way=None):
    base=memory.greet(who,way)
    count=memory.people.get(who,(0,))[0]
    if who in memory.locals or hasattr(way,'x') or who in memory.finds or who in memory.favors:return base
    if count>1:return Reply('back' if count%2==0 else 'hello2',GREETINGS[character(who)][2-count%2])
    return Reply(base.cue,GREETINGS[character(who)][count])


def outlook(who,prior,weather,reply):
    if reply.text or not prior:return reply
    visit=prior[0]
    if weather in (2,5,6):
        return Reply(reply.cue,("Boots on. Out the door.", "My knee warned me about this.",
                                "Great day to stay in and tune the dial.", "I packed soup, just in case.")[character(who)])
    return Reply(reply.cue,OUTLOOK[character(who)][(weather+visit)%3])


def story(who,prior):
    return STORIES[character(who)][prior[0]%2 if prior else 0]


PLANS={
    'walk':("Breaking in my boots.", "Avoiding my inbox.", "Listening for birds.", "Walking off a second breakfast."),
    'shop':("Shopping for a new compass.", "Shopping. I forgot my list.", "Need batteries for my radio.", "I'm out of cinnamon again."),
    'wait':("Waiting for my hiking buddy.", "My friend's late. Again.", "Waiting for someone from the radio club.", "Meeting my lunch date."),
    'work':("Work first. Trails later.", "Off to work. Don't remind me.", "Heading to work. Got my headphones.", "Off to work with a packed lunch."),
    'home':("Going home to dry my boots.", "Home. Couch. In that order.", "Going home to fix my antenna.", "Heading home to bake."),
    'food':("Fueling up for a hike.", "Lunch, if I can beat the line.", "Grabbing a bite before the net.", "Hunting for the best pie in town."),
}


def plans(who,prior,reply):
    if reply.text or reply.cue not in PLANS or (prior and prior[0]%2):return reply
    return Reply(reply.cue,PLANS[reply.cue][character(who)])
