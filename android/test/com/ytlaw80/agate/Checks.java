package com.ytlaw80.agate;
import android.app.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.content.*;
import android.provider.MediaStore;
import android.net.Uri;
import android.graphics.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.zip.*;
import static com.ytlaw80.agate.Engine.*;

public class Checks extends Instrumentation {
    Main app;
    StringBuilder log=new StringBuilder();
    File fixtures;
    ArrayList<Uri> documents=new ArrayList<>();
    void ok(boolean pass,String name){if(!pass)throw new AssertionError(name);log.append("PASS ").append(name).append("\n");}
    @Override public void onCreate(Bundle args){super.onCreate(args);start();}
    TextView get(View v,String name){
        if(v instanceof TextView&&((TextView)v).getText().toString().equals(name))return (TextView)v;
        if(v instanceof ViewGroup)for(int i=0;i<((ViewGroup)v).getChildCount();i++){
            TextView found=get(((ViewGroup)v).getChildAt(i),name);if(found!=null)return found;
        }
        return null;
    }
    void run(Runnable action){
        FutureTask<Void> task=new FutureTask<>(action,null);
        runOnMainSync(task);try{task.get();}catch(Exception e){throw new AssertionError(e);}
        waitForIdleSync();
    }
    void click(String text){run(()->{TextView b=get(app.root,text);if(b==null||!b.performClick())throw new AssertionError(text);});}
    void settled()throws Exception{
        long until=SystemClock.elapsedRealtime()+65000;
        boolean[] busy={true};
        while(busy[0]&&SystemClock.elapsedRealtime()<until){run(()->busy[0]=app.busy);if(busy[0])Thread.sleep(100);}
        if(busy[0])throw new AssertionError("Timeout");
    }
    void snapshot(String name){
        run(()->{
            View view=app.root;
            Bitmap b=Bitmap.createBitmap(view.getWidth(),view.getHeight(),Bitmap.Config.ARGB_8888);
            view.draw(new Canvas(b));
            try(FileOutputStream out=new FileOutputStream(new File(fixtures,name+".png"))){
                Bitmap scaled=Bitmap.createScaledBitmap(b,405,b.getHeight()*405/b.getWidth(),true);
                scaled.compress(Bitmap.CompressFormat.PNG,100,out);
            }catch(Exception e){throw new AssertionError(e);}
        });
    }
    Uri doc(String name,File file)throws Exception{
        ContentValues fields=new ContentValues();fields.put(MediaStore.MediaColumns.DISPLAY_NAME,name);
        fields.put(MediaStore.MediaColumns.MIME_TYPE,"application/octet-stream");
        fields.put(MediaStore.MediaColumns.IS_PENDING,1);
        Uri uri=app.getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,fields);
        documents.add(uri);
        if(file!=null)try(InputStream in=new FileInputStream(file);OutputStream out=app.getContentResolver().openOutputStream(uri)){copy(in,out,MAX);}
        return uri;
    }
    void tests()throws Exception{
        Intent intent=new Intent(getTargetContext(),Main.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_CLEAR_TASK);
        app=(Main)startActivitySync(intent);waitForIdleSync();
        run(()->{if(app.consent!=null&&app.consent.isShowing())app.consent.cancel();});
        ok("off".equals(app.firstRun.update("state")),"dismiss first run without consent");
        fixtures=new File(app.getCacheDir(),"checks");
        ok(app.abi.equals("android64")&&get(app.root,"폴더 선택")!=null,"ARM64 launch");
        snapshot("start");
        int count=0;
        for(String abi:new String[]{"android32","android64"}){
            List<Mod> list=new ArrayList<>();
            for(File f:new File(fixtures,abi).listFiles()){
                if(f.getName().startsWith("._")||!f.getName().endsWith(".geode"))continue;
                Mod m=inspect(f,abi,"");
                if(!m.binary||!m.gd.equals(GD)||!m.sdk.equals(GEODE))throw new AssertionError(m.id);
                count++;list.add(m);
            }
            resolve(list);
            ok(list.size()==1,abi+" fixture");
        }
        File good=new File(fixtures,"android64/test.fixture.geode");
        File wrong=new File(fixtures,"android32/test.fixture.geode");
        File bad=new File(fixtures,"bad.geode");
        try(FileOutputStream f=new FileOutputStream(bad)){f.write(new byte[]{1,2,3});}
        Uri a=doc("good.geode",good),b=doc("bad.geode",bad),c=doc("other.geode",wrong);
        ClipData clip=ClipData.newRawUri("selected",a);clip.addItem(new ClipData.Item(b));clip.addItem(new ClipData.Item(c));
        Intent picked=new Intent();picked.setClipData(clip);run(()->app.onActivityResult(1,Activity.RESULT_OK,picked));settled();
        ok(app.scanned.size()==3&&app.scanned.get(0).binary&&!app.scanned.get(1).error.isEmpty()&&!app.scanned.get(2).binary,"content URI multi-select, malformed archive, wrong ABI");
        snapshot("report");
        Uri tree=android.provider.DocumentsContract.buildTreeDocumentUri("com.ytlaw80.agate.tests.files","mods");
        run(()->app.onActivityResult(2,Activity.RESULT_OK,new Intent().setData(tree)));settled();
        ok(app.scanned.size()==2&&app.scanned.get(0).binary&&app.scanned.get(1).binary,"folder provider, AppleDouble excluded, case-insensitive extension "+app.message);
        snapshot("folder");
        Mod dep=new Mod(),other=new Mod();dep.id="test.mod";dep.requires.put("dep.mod",">=1.2.0");other.id="dep.mod";other.version="1.1.0";
        resolve(Arrays.asList(dep,other));ok(dep.issues.size()==1&&matches("1.2.0",">=v1.2.0")&&!matches("1.0.0-beta.2","1.0.0"),"dependency version gates");
        click("구버전 검색");snapshot("search");click("Bongo Cat    →");settled();
        ok(app.results!=null&&app.results.items.size()>0,"live API search "+app.message);
        Item item=app.results.items.get(0);ok(item.id.equals("natrium.bongo_cat"),"Bongo Cat result");
        snapshot("results");
        run(()->app.fetch(item));settled();
        ok(app.tab==2&&app.saved.size()==1&&app.saved.get(0).hash.equals(item.sha),"CDN download and library "+app.message);
        Mod m=app.saved.get(0);
        ok(m.binary&&m.gd.equals("2.2081")&&m.sdk.equals("5.0.0")&&m.issues.size()>=2,"old version blocked");
        snapshot("library");
        boolean rejected=false;
        try{verify(item,good,"corrupt");}catch(IOException e){rejected=true;}
        ok(rejected,"wrong SHA-256 rejected");
        Uri dst=doc("export.geode",null);
        run(()->{app.exportHash=item.sha;app.onActivityResult(3,Activity.RESULT_OK,new Intent().setData(dst));});settled();
        try(InputStream in=app.getContentResolver().openInputStream(dst)){
            ok(copy(in,new ByteArrayOutputStream(),MAX).equals(item.sha),"export via content resolver identical");
        }
        click("호환성 분석");click("보관함");settled();
        ok(app.saved.size()==1&&app.saved.get(0).hash.equals(item.sha),"reload verified library");
    }
    @Override public void onStart(){
        Bundle result=new Bundle();boolean success=false;
        try{tests();success=true;}catch(Throwable t){log.append(android.util.Log.getStackTraceString(t));}
        finally{
            for(Uri u:documents)try{app.getContentResolver().delete(u,null,null);}catch(Exception ignored){}
            result.putString("stream","\n"+log.toString());finish(success?Activity.RESULT_OK:Activity.RESULT_CANCELED,result);
        }
    }
}
