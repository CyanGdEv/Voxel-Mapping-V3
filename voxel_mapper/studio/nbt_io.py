"""Strict bounded reads around nbtlib, which can tolerate EOF as an End tag."""
class StrictNBTReader:
    def __init__(self,stream):self.stream=stream
    def read(self,size=-1):
        value=self.stream.read(size)
        if size>=0 and len(value)!=size:raise ValueError('Truncated NBT payload')
        return value
    def tell(self):return self.stream.tell()
    def seek(self,*args):return self.stream.seek(*args)
