package com.ytlaw80.agate;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.*;
import android.provider.DocumentsContract.Document;
import java.io.*;

/** Test-only document source. Only static directory names and bundled samples are exposed. */
public class FolderFixture extends ContentProvider {
    @Override public boolean onCreate(){return true;}
    @Override public Cursor query(Uri u,String[] cols,String where,String[] args,String order){
        MatrixCursor c=new MatrixCursor(cols);
        String[] names={"one.geode","._one.geode","second.GEODE","README.txt"};
        for(String name:names){
            MatrixCursor.RowBuilder r=c.newRow();
            for(String col:cols)r.add(name);
        }
        return c;
    }
    @Override public ParcelFileDescriptor openFile(Uri u,String mode)throws FileNotFoundException{
        if(!"r".equals(mode))throw new FileNotFoundException();
        String name=u.getLastPathSegment();
        if(!"one.geode".equals(name)&&!"second.GEODE".equals(name))throw new FileNotFoundException();
        File f=new File(getContext().getCacheDir(),name);
        try(InputStream in=getContext().getAssets().open(name);OutputStream out=new FileOutputStream(f)){
            byte[] buf=new byte[8192];for(int n;(n=in.read(buf))!=-1;)out.write(buf,0,n);
        }catch(IOException e){throw new FileNotFoundException(e.toString());}
        return ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_READ_ONLY);
    }
    @Override public String getType(Uri u){return "application/octet-stream";}
    @Override public Uri insert(Uri u,ContentValues c){throw new UnsupportedOperationException();}
    @Override public int update(Uri u,ContentValues c,String a,String[] b){throw new UnsupportedOperationException();}
    @Override public int delete(Uri u,String a,String[] b){throw new UnsupportedOperationException();}
}
