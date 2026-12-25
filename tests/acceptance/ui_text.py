"""Verify automation text entry; retry dropped characters without logging input values."""
def enter_verified_text(value, reset, write, settle, read_values):
    for attempt,chunk in enumerate([len(value) or 1,4,1],1):
        reset()
        for start in range(0,len(value),chunk):write(value[start:start+chunk])
        settle()
        if value in read_values():return attempt
    raise AssertionError('Filename input did not preserve the requested text')
