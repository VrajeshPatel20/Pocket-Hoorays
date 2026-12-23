"""A physical visual-story contract. Each concept has three real on-screen states."""
CONCEPTS={
    'tabs': {
        'theme':'rest','actions':['tabs_arrive','tabs_close','tabs_music'],
        'beats':['A swarm of open browser cards appears around the overwhelmed lead.',
                 'The second character reacts; the cards visibly close one by one.',
                 'One golden music card remains and pulses; both characters relax and dance.'],
        'direction':'Relatable adult overthinking / multitasking joke. The remaining tab is music. Do not suggest cards or people that are not on screen.',
        'stage':'balcony'},
    'checklist': {
        'theme':'small_steps','actions':['list_overflow','list_fold','list_check'],
        'beats':['An absurdly long paper checklist unfurls in front of the lead.',
                 'The list visibly folds into a single empty checkbox.',
                 'The checkbox ticks with an emphatic pop and a small confetti payoff.'],
        'direction':'Relatable productivity pressure with a sharp joke about a tiny win. The list has abstract lines, not readable tasks.',
        'stage':'kitchen'},
    'battery': {
        'theme':'self_kindness','actions':['battery_low','battery_charge','battery_full'],
        'beats':['A large amber 4% battery prop flickers beside the exhausted lead.',
                 'A charging bolt appears and the battery visibly fills.',
                 'A green full battery pulses gently; both characters relax.'],
        'direction':'A low-social-battery or tired adult joke. The character recharges by resting; no phones or cables are modeled.',
        'stage':'balcony'},
    'storm': {
        'theme':'hope','actions':['storm_rain','storm_clear','storm_sun'],
        'beats':['A little rain cloud hovers above the worried lead, with visible falling drops.',
                 'The cloud slides away, the rain stops and light breaks through.',
                 'A bright felt-like sun appears in the middle, with warm rays and a happy reaction.'],
        'direction':'A little emotional weather joke about an unexpectedly better day. No umbrellas or other objects.',
        'stage':'garden'},
    'trophy': {
        'theme':'self_belief','actions':['trophy_tiny','trophy_grow','trophy_confetti'],
        'beats':['A ludicrously tiny gold trophy pops into the space between the characters.',
                 'The trophy grows in a comic oversized reveal.',
                 'The trophy shines and paper confetti rains as both characters react.'],
        'direction':'Make an absurdly small everyday accomplishment feel like winning an award. The trophy is a floating visual metaphor, not held.',
        'stage':'woodland'},
    'progress': {
        'theme':'patience','actions':['progress_compare','progress_reset','progress_win'],
        'beats':['Two different progress meters appear, one nearly empty and one nearly full.',
                 'The meters separate and the small meter advances by one visible notch.',
                 'The small meter glows and produces a celebratory spark.'],
        'direction':'A funny adult comparison trap, followed by a tiny personal win; do not suggest a race or unseen competitors.',
        'stage':'garden'},
}
ACTION_CONTRACT={action:beat for concept in CONCEPTS.values() for action,beat in zip(concept['actions'],concept['beats'])}
