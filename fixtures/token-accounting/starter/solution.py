def usage(tokenizer,reasoning,prompt_tokens,completion_tokens):
    count=len(tokenizer.encode(reasoning)) if reasoning else 0
    return {'prompt':prompt_tokens,'completion':completion_tokens,'total':prompt_tokens+completion_tokens,'reasoning':count}
