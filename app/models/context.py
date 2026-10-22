"""Configured token windows, without starting or loading a model worker."""
def context_limits(engine):
    foreground=getattr(engine,'gpu',None) or engine
    background=getattr(engine,'cpu',None)
    def size(value):
        settings=getattr(value,'settings',{})
        raw=settings.get('context_size') if isinstance(settings,dict) else None
        return int(raw) if isinstance(raw,(int,float)) and raw>0 else None
    return {'context_size':size(foreground),'background_context_size':size(background) if background else None}
