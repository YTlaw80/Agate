package com.ytlaw80.agate;

import android.app.*;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import android.widget.Toast;
import java.io.*;
import java.security.*;
import java.util.*;
import org.json.JSONObject;

final class Incidents {
    static final int REVIEW=71,AUTO=72,MANUAL=73;
    static final int READ=Intent.FLAG_GRANT_READ_URI_PERMISSION;
    static final String[] COLUMNS={Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME,
        Document.COLUMN_SIZE,Document.COLUMN_LAST_MODIFIED,Document.COLUMN_MIME_TYPE};
    static final long DAY=86400000L;
    final Main app;
    final SharedPreferences prefs;
    final ContentResolver resolver;
    final boolean debug;
    static final Object LOCK=new Object();
    Incidents(Main main,boolean debug){
        app=main;this.debug=debug;
        prefs=main.getSharedPreferences("incidents",Context.MODE_PRIVATE);
        resolver=main.getContentResolver();
    }
    void notifyUser(String text){
        app.runOnUiThread(()->Toast.makeText(app,text,Toast.LENGTH_LONG).show());
    }
    void settings(){
        String mode=prefs.getString("mode","off");
        String label=mode.equals("auto")?"요약만 자동 전송":mode.equals("review")?"보내기 전에 확인":"꺼짐";
        String[] actions={"폴더 선택 · 보내기 전에 확인","폴더 선택 · 요약만 자동 전송",
                          "파일 직접 선택 · 보내기 전에 확인","지금 확인 및 재시도","끄고 대기열 삭제"};
        new AlertDialog.Builder(app).setTitle("모드 오류 제보 · "+label)
          .setItems(actions,(d,i)->{
            if(i==4){disable();notifyUser("제보를 끄고 대기열을 지웠어요.");}
            else if(i==3){if(mode.equals("off"))notifyUser("먼저 폴더나 파일을 선택하세요.");else scan(null,true);}
            else new AlertDialog.Builder(app).setTitle(actions[i])
              .setMessage("동의 후 새로 작성된 Geode .log만 확인해요. 폴더는 다음 실행부터 읽고, 직접 고른 파일은 한 번만 읽어요. 모드 ID·버전, OS, GD·Geode 버전, 오류 종류와 근거, 임의의 사건 번호만 Agate로 보내요. 원문은 보내지 않아요.\n\n자동 전송은 로더가 한 모드의 실패를 명시한 경우만 가능해요. 크래시는 먼저 확인해요. 설정을 바꾸면 기존 대기열을 비워요. 전송 실패 시 최대 7일 동안 재시도해요.")
              .setNegativeButton("취소",null).setPositiveButton("동의하고 선택",(a,b)->{
                Intent pick=new Intent(i==2?Intent.ACTION_OPEN_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT_TREE);
                if(i==2)pick.addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                else pick.addFlags(Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
                app.launch(pick.addFlags(READ),REVIEW+i);
              }).show();
          }).setNegativeButton("닫기",null).show();
    }
    void disable(){
        synchronized(LOCK){
            String old=prefs.getString("tree","");
            prefs.edit().clear().commit();
            if(!old.isEmpty())try{resolver.releasePersistableUriPermission(Uri.parse(old),READ);}
            catch(SecurityException ignored){}
        }
    }
    void selected(int code,Uri uri){
        if(uri==null||!"content".equals(uri.getScheme()))return;
        if(code==MANUAL){
            if(!prefs.getString("mode","off").equals("review")||prefs.contains("tree")){
                disable();
                prefs.edit().putString("mode","review").putLong("since",System.currentTimeMillis()).commit();
            }
            scan(uri,true);
            return;
        }
        disable();
        try{
            resolver.takePersistableUriPermission(uri,READ);
            prefs.edit().putString("tree",uri.toString()).putLong("since",System.currentTimeMillis())
                 .putString("mode",code==AUTO?"auto":"review").commit();
            notifyUser("새 로그부터 확인할게요.");
        }catch(SecurityException e){notifyUser("폴더 권한을 저장할 수 없어요. 파일 직접 선택을 사용하세요.");}
    }
    boolean active(long since){
        if(since==0||prefs.getLong("since",0)!=since)return false;
        String tree=prefs.getString("tree",null);
        if(tree==null)return prefs.getString("mode","").equals("review");
        for(UriPermission p:resolver.getPersistedUriPermissions())
            if(p.isReadPermission()&&tree.equals(p.getUri().toString()))return true;
        return false;
    }
    static String hex(byte[] data){
        StringBuilder b=new StringBuilder();
        for(byte v:data)b.append(Integer.toHexString(256+(v&255)).substring(1));
        return b.toString();
    }
    static String hash(String s)throws GeneralSecurityException{
        return hex(MessageDigest.getInstance("SHA-256").digest(s.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    }
    void collect(long since,Uri manual,long day)throws Exception{
        String tree=prefs.getString("tree",null);
        if(tree==null&&manual==null)return;
        Uri root=tree==null?null:Uri.parse(tree);
        Uri query=manual!=null?manual:DocumentsContract.buildChildDocumentsUriUsingTree(root,DocumentsContract.getTreeDocumentId(root));
        try(Cursor c=resolver.query(query,COLUMNS,null,null,null)){
            if(c==null)throw new IOException();
            int count=0;
            while(c.moveToNext()&&active(since)&&count<32){
                String name=c.getString(1);
                long size=c.getLong(2),modified=c.getLong(3);
                if(name==null||name.startsWith(".")||!name.toLowerCase(Locale.ROOT).endsWith(".log")
                    ||size<1||size>2097152||modified<=since||modified>System.currentTimeMillis()
                    ||Document.MIME_TYPE_DIR.equals(c.getString(4)))continue;
                Uri file=manual!=null?manual:DocumentsContract.buildDocumentUriUsingTree(root,c.getString(0));
                String seen="seen."+hash(file.toString());
                if(prefs.contains(seen))continue;
                count++;
                byte[] data=new byte[(int)size];
                try(InputStream in=resolver.openInputStream(file)){
                    if(in==null)continue;
                    new DataInputStream(in).readFully(data);
                    if(in.read()!=-1)continue;
                }
                try(Cursor check=resolver.query(file,COLUMNS,null,null,null)){
                    if(check==null||!check.moveToFirst()||check.getLong(2)!=size||check.getLong(3)!=modified)continue;
                }
                Map<String,String> summary=Evidence.parse(new String(data,"UTF-8").replaceFirst("^\uFEFF",""));
                synchronized(LOCK){
                    if(!active(since))return;
                    SharedPreferences.Editor e=prefs.edit().putBoolean(seen,true);
                    if(summary!=null){
                        String fingerprint=hash(summary.toString());
                        String key="q."+fingerprint;
                        if(!prefs.contains(key)&&prefs.getLong("day."+fingerprint,-1)!=day){
                            int pending=0;
                            for(String k:prefs.getAll().keySet())if(k.startsWith("q."))pending++;
                            if(pending>=40)return;
                            byte[] event=new byte[32];new SecureRandom().nextBytes(event);
                            summary.put("event",hex(event));
                            boolean auto="auto".equals(prefs.getString("mode",""))&&"load".equals(summary.get("evidence"));
                            JSONObject item=new JSONObject().put("data",new JSONObject(summary)).put("day",day).put("ready",auto);
                            e.putString(key,item.toString()).putLong("day."+fingerprint,day);
                        }
                    }
                    e.commit();
                }
            }
        }
    }
    void scan(Uri file,boolean interactive){
        long since=prefs.getLong("since",0);
        if(since==0)return;
        app.worker.execute(()->{
            try{
                if(!active(since))throw new SecurityException();
                long day=System.currentTimeMillis()/DAY;
                collect(since,file,day);
                int budget=8;
                String review=null;
                boolean pending=false;
                for(String key:prefs.getAll().keySet()){
                    if(!key.startsWith("q."))continue;
                    String raw=prefs.getString(key,null);
                    if(raw==null||!active(since))return;
                    JSONObject item=new JSONObject(raw);
                    long age=day-item.getLong("day");
                    if(age<0||age>=7){remove(key,raw);continue;}
                    if(!item.getBoolean("ready")){review=key;continue;}
                    if(budget--<=0||debug){pending=true;continue;}
                    try{
                        if(FirstRun.submit(true,item.getJSONObject("data").toString())){remove(key,raw);continue;}
                    }catch(IOException ignored){}
                    pending=true;budget=0;
                }
                if(review!=null)ask(since,review);
                else if(interactive)notifyUser(pending?"전송 대기 중이에요.":"확인을 마쳤어요. 대기 중인 요약이 없어요.");
            }catch(SecurityException ex){
                synchronized(LOCK){if(prefs.getLong("since",0)==since)disable();}
                notifyUser("접근 권한이 없어 제보를 끄고 대기열을 지웠어요.");
            }catch(Exception ex){if(interactive)notifyUser("로그를 확인할 수 없어요. 파일 권한과 형식을 확인하세요.");}
        });
    }
    void remove(String key,String raw){
        synchronized(LOCK){if(raw.equals(prefs.getString(key,null)))prefs.edit().remove(key).commit();}
    }
    void ask(long since,String key)throws Exception{
        String raw=prefs.getString(key,null);
        if(raw==null)return;
        JSONObject item=new JSONObject(raw),s=item.getJSONObject("data");
        String label=s.getString("evidence").equals("frame")?"크래시 스택에 등장 · 원인 미확정":"로드 실패 · 로더 명시";
        String msg=label+"\n"+s.getString("mod")+" v"+s.getString("version")+"\nAndroid · GD "+s.getString("gd")+" · Geode "+s.getString("geode")+"\n\n이 요약과 임의의 사건 번호만 보낼까요?";
        item.put("ready",true);
        app.runOnUiThread(()->{
            if(app.isDestroyed()||app.isFinishing()||!active(since)||!raw.equals(prefs.getString(key,null)))return;
            new AlertDialog.Builder(app).setTitle("모드 오류 제보").setMessage(msg)
                .setNegativeButton("삭제",(d,i)->{remove(key,raw);scan(null,false);})
                .setNeutralButton("나중에",null).setPositiveButton("보내기",(d,i)->{
                    if(raw.equals(prefs.getString(key,null)))prefs.edit().putString(key,item.toString()).commit();
                    scan(null,true);
                }).show();
        });
    }
}
