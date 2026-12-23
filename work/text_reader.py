import asyncio,re,time
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.graphics.imaging import SoftwareBitmap,BitmapPixelFormat
from winrt.windows.storage.streams import Buffer
from winrt.windows.globalization import Language

def fit_for_ocr(image,scale=1.0):
    scale=min(scale,OcrEngine.max_image_dimension/max(image.size))
    gray=image.convert('L')
    if scale==1:return gray
    return gray.resize(tuple(max(1,round(n*scale)) for n in image.size))

def enlarge_for_ocr(image):
    return fit_for_ocr(image,1.5)

class TextReader:
    def __init__(self,stop):
        self.stop=stop
        self.loop=None
    def start(self):
        self.loop=asyncio.new_event_loop()
        self.ocr=OcrEngine.try_create_from_language(Language('en-US')) or OcrEngine.try_create_from_user_profile_languages()
        if not self.ocr:raise RuntimeError('English OCR unavailable')
    async def scan(self,image):
        image=fit_for_ocr(image)
        raw=image.tobytes()
        buf=Buffer(len(raw));buf.length=len(raw)
        memoryview(buf)[:]=raw
        bitmap=SoftwareBitmap.create_copy_from_buffer(buf,BitmapPixelFormat.GRAY8,image.width,image.height)
        try:
            result=await self.ocr.recognize_async(bitmap)
            return [line.text for line in result.lines]
        finally:bitmap.close()
    def describe(self,image):
        lines=self.loop.run_until_complete(self.scan(image))
        seen=set()
        relevant=[];other=[]
        for line in lines:
            line=' '.join(line.split())
            if len(line)<3 or line in seen:continue
            seen.add(line)
            if re.search(r'(?i)password|passcode|secret|api.?key|token|bearer|verification code|private key|connectionstring|sk-proj',line):continue
            line=re.sub(r'(?i)\b[\w.+-]+@[\w.-]+|\b[a-z0-9_./+=-]{28,}|\b\d{6,}\b','[hidden]',line)
            if re.search(r'(?i)error|exception|warning|failed|missing|CS[0-9]{4}|\.cs\b|Unity|Rider|console',line):
                relevant.append(line[:160])
            else:other.append(line[:100])
        context=' | '.join((relevant+other)[:14])[:650]
        return 'Screen text (OCR only): '+(context or 'No legible text found.')
    def close(self):
        if self.loop:self.loop.close()
