package com.ytlaw80.agate;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.provider.DocumentsContract.Document;
import java.io.*;
import java.util.*;
import static com.ytlaw80.agate.Engine.*;

/** Only documents explicitly picked by the user, with no permission retained. */
final class Storage {
    final ContentResolver resolver;
    final File cache,library;
    Storage(Context ctx){
        resolver=ctx.getContentResolver();
        cache=ctx.getCacheDir(); library=new File(ctx.getFilesDir(),"verified");
    }
    List<Uri> children(Uri tree)throws Exception{
        Uri root=DocumentsContract.buildChildDocumentsUriUsingTree(tree,DocumentsContract.getTreeDocumentId(tree));
        ArrayList<Uri> files=new ArrayList<>();
        try(Cursor c=resolver.query(root,new String[]{Document.COLUMN_DOCUMENT_ID,Document.COLUMN_DISPLAY_NAME},null,null,null)){
            require(c!=null,"폴더에 접근할 수 없어요");
            while(c.moveToNext()){
                if(c.getString(1)!=null&&!c.getString(1).startsWith("._")&&c.getString(1).toLowerCase(Locale.ROOT).endsWith(".geode")){
                    files.add(DocumentsContract.buildDocumentUriUsingTree(tree,c.getString(0)));
                    require(files.size()<=300,"한 번에 300개까지 선택하세요");
                }
            }
        }
        return files;
    }
    static String error(Exception e){
        if(e instanceof java.util.zip.ZipException)return "ZIP 손상 또는 지원하지 않는 압축 방식";
        if(e instanceof org.json.JSONException)return "모드 정보 형식 오류";
        if(e instanceof java.net.UnknownHostException||e instanceof java.net.SocketTimeoutException)return "네트워크를 확인하고 다시 시도하세요";
        if(e instanceof SecurityException)return "파일을 다시 선택하세요";
        return e instanceof IOException&&e.getMessage()!=null?clean(e.getMessage()):"처리할 수 없는 파일 또는 응답";
    }
    List<Mod> scan(List<Uri> files,String abi)throws Exception{
        require(!files.isEmpty(),"이 폴더에는 .geode 파일이 없어요");
        require(files.size()<=300,"한 번에 300개까지 선택하세요");
        ArrayList<Mod> list=new ArrayList<>();
        for(Uri uri:files){
            File temp=File.createTempFile("scan-",".tmp",cache);
            try{
                require("content".equals(uri.getScheme()),"문서 선택기에서 파일을 고르세요");
                String digest;
                try(InputStream in=resolver.openInputStream(uri);OutputStream out=new FileOutputStream(temp)){
                    require(in!=null,"파일을 열 수 없어요"); digest=copy(in,out,MAX);
                }
                list.add(inspect(temp,abi,digest));
            }catch(Exception ex){
                Mod m=new Mod(); m.name="파일 "+(list.size()+1);
                try(Cursor c=resolver.query(uri,new String[]{Document.COLUMN_DISPLAY_NAME},null,null,null)){
                    if(c!=null&&c.moveToFirst()&&c.getString(0)!=null)m.name=clean(c.getString(0));
                }catch(Exception ignored){}
                m.error=error(ex);list.add(m);
            }finally{temp.delete();}
        }
        resolve(list);return list;
    }
    File location(String sha)throws Exception{
        require(sha.matches("[a-f0-9]{64}"),"파일 지문 오류");
        return new File(library,sha+".geode");
    }
    Mod fetch(Item item)throws Exception{
        require(library.isDirectory()||library.mkdirs(),"저장 공간을 확인하세요");
        File temp=File.createTempFile("fetch-",".tmp",library);
        try{
            Mod mod=download(item,temp);
            require(temp.renameTo(location(item.sha)),"원본 저장 실패");
            return mod;
        }finally{temp.delete();}
    }
    List<Mod> saved(String abi)throws Exception{
        List<Mod> list=new ArrayList<>();
        File[] files=library.listFiles((dir,n)->n.matches("[a-f0-9]{64}\\.geode"));
        if(files==null)return list;
        Arrays.sort(files,(a,b)->Long.compare(b.lastModified(),a.lastModified()));
        for(File f:files){
            String expected=f.getName().substring(0,64);
            check(f,expected);
            list.add(inspect(f,abi,expected));
        }
        resolve(list);return list;
    }
    void check(File f,String expected)throws Exception{
        try(InputStream in=new FileInputStream(f)){
            OutputStream sink=new OutputStream(){public void write(int b){}public void write(byte[] b,int off,int len){}};
            require(copy(in,sink,MAX).equals(expected),"저장된 원본의 SHA-256 불일치");
        }
    }
    void export(String hash,Uri uri)throws Exception{
        File file=location(hash); check(file,hash);
        require("content".equals(uri.getScheme()),"파일 선택기에서 저장 위치를 고르세요");
        try(InputStream in=new FileInputStream(file); OutputStream out=resolver.openOutputStream(uri,"wt")){
            require(out!=null&&copy(in,out,MAX).equals(hash),"파일 내보내기 실패");
        }
    }
}
