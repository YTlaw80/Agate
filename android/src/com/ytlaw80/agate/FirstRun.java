package com.ytlaw80.agate;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.SecureRandom;
import javax.net.ssl.HttpsURLConnection;
import java.net.URL;

/** One optional receipt. No access to game, account, or device identifiers. */
final class FirstRun {
    interface Sender { boolean post(String version,String token) throws IOException; }
    static final long WEEK = 7L*24*60*60*1000;
    static final Object LOCK = new Object();
    final Path file;
    final String version;
    final Sender sender;

    FirstRun(File folder,String version,Sender sender){
        file=new File(folder,"first-run.txt").toPath();
        this.version=version;
        this.sender=sender;
    }
    static boolean post(String version,String token) throws IOException {
        String body="{\"platform\":\"android\",\"version\":\""+version+"\",\"token\":\""+token+"\"}";
        return submit(false,body);
    }
    static boolean submit(boolean incident,String body) throws IOException {
        URL url=new URL("https://agate.ytlaw80.com/api/"+(incident?"incidents":"installs"));
        HttpsURLConnection c=(HttpsURLConnection)url.openConnection();
        try {
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(5000);
            c.setReadTimeout(5000);
            c.setRequestMethod("POST");
            c.setRequestProperty("Content-Type","application/json");
            c.setRequestProperty("User-Agent","Agate");
            c.setRequestProperty("X-Agate","1");
            c.setUseCaches(false);
            c.setDoOutput(true);
            try(OutputStream out=c.getOutputStream()){out.write(body.getBytes(StandardCharsets.UTF_8));}
            if(c.getResponseCode()!=200)return false;
            try(InputStream in=c.getInputStream()){
                for(byte b:"{\"ok\":true}".getBytes(StandardCharsets.US_ASCII))if(in.read()!=b)return false;
                return in.read()==-1;
            }
        } finally {c.disconnect();}
    }
    private void save(String value) throws IOException {
        File tmp=File.createTempFile("choice",".tmp",file.toFile().getParentFile());
        try{
            try(FileOutputStream out=new FileOutputStream(tmp)){
                out.write(value.getBytes(StandardCharsets.US_ASCII));
                out.getFD().sync();
            }
            Files.move(tmp.toPath(),file,StandardCopyOption.REPLACE_EXISTING,StandardCopyOption.ATOMIC_MOVE);
        }finally{tmp.delete();}
    }
    private String read(long now) throws IOException {
        if(Files.notExists(file))return "ask";
        String s=new String(Files.readAllBytes(file),StandardCharsets.US_ASCII);
        if(s.matches("sent|off|expired"))return s;
        if(!s.matches("pending [0-9]{1,16} [0-9]+[.][0-9]+[.][0-9]+ [a-f0-9]{64}"))return "unavailable";
        long age=now-Long.parseLong(s.split(" ")[1]);
        if(age<0||age>WEEK){save("expired");return "expired";}
        return s;
    }
    String update(String action){
        try {
            String s;
            synchronized(LOCK){
                long now=System.currentTimeMillis();
                s=read(now);
                if(action.equals("accept")&&(s.equals("ask")||s.equals("off"))){
                    byte[] bytes=new byte[32];
                    new SecureRandom().nextBytes(bytes);
                    StringBuilder hex=new StringBuilder();
                    for(byte b:bytes)hex.append(Integer.toHexString(256+(b&255)).substring(1));
                    save("pending "+now+" "+version+" "+hex);
                    return "pending";
                }
                if(action.equals("decline")&&(s.equals("ask")||s.startsWith("pending "))){
                    String choice=s.equals("ask")?"off":"expired";
                    save(choice);
                    return choice;
                }
                if(!action.equals("send")||!s.startsWith("pending "))return s.split(" ")[0];
            }
            String[] fields=s.split(" ");
            if(!sender.post(fields[2],fields[3]))return "pending";
            synchronized(LOCK){
                String latest=read(System.currentTimeMillis());
                if(latest.equals(s)){save("sent");return "sent";}
                return latest.split(" ")[0];
            }
        }catch(IOException|RuntimeException e){return "unavailable";}
    }
}
