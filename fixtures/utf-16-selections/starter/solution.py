def selected_text(text,location,length):
    if location<0 or length<0 or location+length>len(text):raise ValueError('range')
    return text[location:location+length]
