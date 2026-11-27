from Cores.Services.ai_futures import models as _models
from Cores.Services.ai_futures import profiles as _profiles
from Cores.Services.ai_futures.converters import markup as _markup
from Cores.Services.ai_futures.converters import training as _training
CORPUS_PATH="training/cpt/corpus.txt"
TEXT_FORMATS=("markdown","plain")
DEFAULT_TEXT_FORMAT="markdown"
DEFAULT_MIN_TOKENS=8
PARQUET_FORMAT="parquet"
TEXT_SCHEMA={"title":"LOYA CPT text","type":"object","required":["id","text","metadata"],"additionalProperties":False,"properties":{"id":{"type":"string","pattern":_models.RECORD_ID_PATTERN},"text":{"type":"string","minLength":1},"metadata":_training.METADATA_SCHEMA}}
PARQUET_COLUMNS=("id","text","record_type","source_record_id","source_key","licenses","content_hash","token_estimate")
class CptConverter(_training.TrainingConverter):
    profile_id=_profiles.CPT
    def settings(self,context):
        options=self.options(context)
        text_format=str(options.get("text_format") or DEFAULT_TEXT_FORMAT)
        if text_format not in TEXT_FORMATS:raise ValueError("Choose markdown or plain text for the CPT corpus.")
        minimum=options.get("min_tokens",DEFAULT_MIN_TOKENS)
        if isinstance(minimum,bool) or not isinstance(minimum,int) or minimum<0:raise ValueError("The minimum CPT text length is a whole number of tokens.")
        return text_format,minimum,bool(options.get("txt",True)),self.parquet_enabled(options)
    def parquet_enabled(self,options):
        if not options.get(PARQUET_FORMAT):return False
        if _profiles.optional_format_available(PARQUET_FORMAT):return True
        self.notice("parquet_unavailable","Parquet output needs the optional pyarrow package, so the corpus was written as JSONL and TXT only.")
        return False
    def convert(self,record,context):
        if not self.accepts(record):return self.skip(record,"not_accepted")
        text_format,minimum,write_txt,write_parquet=self.settings(context);framework_ids=self.frameworks(context)
        body=_markup.record_body(record)
        if not _markup.meaningful(body.text):return self.skip(record,"no_content")
        text=_markup.document_text(record,body)
        if text_format=="plain":text=_markup.markdown_to_plain(text)
        tokens=_markup.estimate_tokens(text)
        if tokens<minimum:return self.skip(record,"too_short")
        payload={"id":_models.derived_id(record.id,"cpt:"+text_format),"text":text,"metadata":self.metadata(record,"corpus_text","content",text)}
        rows=[self.row(record,payload,tokens=tokens)]
        if write_txt:rows.append(self.row(record,text.rstrip("\n")+"\n\n",CORPUS_PATH,"txt",tokens))
        if write_parquet:
            metadata=payload["metadata"]
            rows.append(self.row(record,{"id":payload["id"],"text":text,"record_type":record.record_type,"source_record_id":record.id,"source_key":metadata["source_key"],"licenses":list(metadata["licenses"]),"content_hash":record.content_hash,"token_estimate":tokens},self.split_path(PARQUET_FORMAT),PARQUET_FORMAT,tokens))
        rows.extend(self.framework_rows(record,payload,framework_ids,tokens))
        return rows
