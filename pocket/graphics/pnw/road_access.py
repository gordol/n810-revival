"""Motor traffic directions relative to the source map's ordered nodes."""

def motor_direction(tags):
    """Return +1, -1 or 0 for both directions. None means no fixed open lane."""
    one=tags.get('oneway:motor_vehicle',tags.get('oneway:vehicle',tags.get('oneway')))
    if one in ('reversible','alternating'):return None
    forward=tags.get('motor_vehicle:forward',tags.get('vehicle:forward')) not in ('no','private')
    backward=tags.get('motor_vehicle:backward',tags.get('vehicle:backward')) not in ('no','private')
    if one in ('yes','true','1'):backward=False
    elif one in ('-1','reverse'):forward=False
    elif one is None and (tags.get('highway') in ('motorway','motorway_link') or tags.get('junction') in ('roundabout','circular')):
        backward=False
    if forward and backward:return 0
    if forward:return 1
    if backward:return -1
    return None

def passage_kind(tags):
    if tags.get('tunnel') in ('yes','building_passage') or tags.get('covered')=='yes':
        return 'tunnel'
    if tags.get('highway') in ('motorway','motorway_link'):
        try:
            if int(tags.get('layer',0))<0:return 'cut'
        except ValueError:pass
    return None
