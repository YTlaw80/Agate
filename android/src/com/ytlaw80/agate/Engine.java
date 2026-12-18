package com.ytlaw80.agate;

import org.json.*;
import java.io.*;
import java.net.*;
import java.security.*;
import java.util.*;
import java.util.regex.*;
import java.util.zip.*;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Bounded read-only diagnostics. Never extract native libraries or execute mod code. */
final class Engine {
    static final String GD="2.2091", GEODE="6.1.0", API="https://api.geode-sdk.org/v1/mods";
    static final int MB=1024*1024, MAX=96*MB;
    static final Pattern ID=Pattern.compile("[a-z0-9_-]+\\.[a-z0-9_-]+");
    static final Pattern VERSION=Pattern.compile("v?(\\d+)\\.(\\d+)\\.(\\d+)(?:-(alpha|beta|prerelease)(?:\\.(\\d+))?)?");
    static void require(boolean yes,String why)throws IOException {if(!yes) throw new IOException(why);}
    static String clean(String s){return s.replaceAll("[\\p{Cntrl}\\p{Cf}]"," ").trim();}
    static String hex(byte[] b){
        StringBuilder s=new StringBuilder();
        for(byte v:b) s.append(Character.forDigit((v>>4)&15,16)).append(Character.forDigit(v&15,16));
        return s.toString();
    }
    static String copy(InputStream in,OutputStream out,int limit)throws Exception{
        MessageDigest hash=MessageDigest.getInstance("SHA-256");
        byte[] buf=new byte[32768]; int total=0,n;
        while((n=in.read(buf))!=-1){
            require((total+=n)<=limit,"파일 크기 제한 초과");
            hash.update(buf,0,n); out.write(buf,0,n);
        }
        require(total>0,"빈 파일");
        return hex(hash.digest());
    }
    static int[] ver(String value)throws Exception{
        Matcher m=VERSION.matcher(value);require(m.matches(),"버전 정보 오류");
        int stage=m.group(4)==null?3:Arrays.asList("alpha","beta","prerelease").indexOf(m.group(4));
        return new int[]{Integer.parseInt(m.group(1)),Integer.parseInt(m.group(2)),Integer.parseInt(m.group(3)),stage,m.group(5)==null?0:Integer.parseInt(m.group(5))};
    }
    static boolean matches(String version,String rule)throws Exception{
        if(rule.equals("*"))return true;
        String op=rule.replaceFirst("^(>=|<=|=|>|<)?.*$","$1");
        int[] v=ver(version),r=ver(rule.substring(op.length()));
        if(v[0]!=r[0])return false;
        int cmp=0;
        for(int i=1;i<v.length&&cmp==0;i++)cmp=Integer.compare(v[i],r[i]);
        switch(op){case "=":return cmp==0;case "<":return cmp<0;case "<=":return cmp<=0;case ">":return cmp>0;default:return cmp>=0;}
    }
    static class Mod {
        String id="",name="",version="",gd="",sdk="",hash="",error="";
        boolean binary;
        final List<String> issues=new ArrayList<>(),notes=new ArrayList<>();
        final Map<String,String> requires=new LinkedHashMap<>(),conflicts=new LinkedHashMap<>();
        String status(){return !error.isEmpty()?"분석 오류":!issues.isEmpty()?"조건 불일치":!notes.isEmpty()?"확인 필요":"조건 충족";}
    }
    static void rules(Mod mod,Object field,boolean dep,String abi)throws Exception{
        if(field==null)return;
        JSONObject all=new JSONObject();
        if(field instanceof JSONArray){
            JSONArray list=(JSONArray)field;
            for(int i=0;i<list.length();i++){JSONObject x=list.getJSONObject(i); all.put(x.getString("id"),x);}
        }else{require(field instanceof JSONObject,"의존성 형식 오류"); all=(JSONObject)field;}
        require(all.length()<=256,"의존성 수 초과");
        for(Iterator<String> it=all.keys();it.hasNext();){
            String id=it.next();
            require(id.length()<=128 && ID.matcher(id).matches(),"의존성 ID 오류");
            Object entry=all.get(id);
            JSONObject spec=entry instanceof String?new JSONObject().put("version",entry):all.getJSONObject(id);
            JSONArray platforms=spec.optJSONArray("platforms");
            if(platforms!=null){
                boolean applies=false;
                for(int j=0;j<platforms.length();j++) applies|=Arrays.asList("android","mobile",abi).contains(platforms.getString(j));
                if(!applies)continue;
            }
            if(!spec.optBoolean(dep?"required":"breaking",true))continue;
            if(spec.has("importance")&&!spec.getString("importance").equals(dep?"required":"breaking"))continue;
            String rule=spec.getString("version");
            matches("1.0.0",rule);
            (dep?mod.requires:mod.conflicts).put(id,rule);
        }
    }
    static Mod inspect(File f,String abi,String digest)throws Exception{
        Mod m=new Mod();m.hash=digest;
        require(f.length()>0 && f.length()<=MAX,"파일 크기 제한 초과");
        try(ZipFile z=new ZipFile(f)){
            require(z.size()<=20000,"ZIP 항목 수 초과");
            HashSet<String> seen=new HashSet<>();
            Enumeration<? extends ZipEntry> entries=z.entries();
            while(entries.hasMoreElements())require(seen.add(entries.nextElement().getName()),"중복된 ZIP 항목");
            ZipEntry meta=z.getEntry("mod.json");
            require(meta!=null&&meta.getSize()>0&&meta.getSize()<=MB,"mod.json 누락 또는 크기 오류");
            ByteArrayOutputStream buf=new ByteArrayOutputStream();
            try(InputStream in=z.getInputStream(meta)){copy(in,buf,MB);}
            byte[] raw=buf.toByteArray();CRC32 crc=new CRC32();crc.update(raw);
            require(crc.getValue()==meta.getCrc()&&raw.length==meta.getSize(),"mod.json 손상");
            JSONObject json=new JSONObject(new String(raw,UTF_8));
            m.id=json.getString("id");m.name=clean(json.getString("name"));
            require(m.id.length()<=128&&ID.matcher(m.id).matches()&&!m.name.isEmpty()&&m.name.length()<=180,"모드 정보 오류");
            m.version=json.getString("version").replaceFirst("^v","");ver(m.version);
            m.sdk=json.getString("geode").replaceFirst("^v","");
            int[] sdk=ver(m.sdk),target=ver(GEODE);
            if(sdk[0]!=target[0]||sdk[1]>target[1])m.issues.add("Geode "+m.sdk+" 대상");
            else if(sdk[3]!=3)m.notes.add("시험 버전 SDK");
            Object gd=json.get("gd");m.gd=gd instanceof JSONObject?((JSONObject)gd).optString("android",""):json.getString("gd");
            require(m.gd.matches("(?:[0-9]{1,4}\\.[0-9]{1,8}|\\*|)"),"GD 버전 정보 오류");
            if(m.gd.equals("*"))m.notes.add("GD 버전 제한 없음");
            else if(!m.gd.equals(GD))m.issues.add(m.gd.isEmpty()?"Android 미지원":"GD "+m.gd+" 대상");
            ZipEntry code=z.getEntry(m.id+"."+abi+".so");
            boolean wide=abi.equals("android64");
            if(code==null)m.issues.add((wide?"ARM64":"ARM32")+" 파일 없음");
            else{
                require(code.getSize()>=52&&code.getSize()<=128*MB,"ELF 크기 오류");
                byte[] header=new byte[wide?64:52];
                try(DataInputStream in=new DataInputStream(z.getInputStream(code))){in.readFully(header);}
                m.binary=header[0]==127&&header[1]=='E'&&header[2]=='L'&&header[3]=='F'&&header[4]==(wide?2:1)&&header[5]==1&&header[16]==3&&header[17]==0&&(header[18]&255)==(wide?183:40)&&header[19]==0;
                if(!m.binary)m.issues.add("ELF 아키텍처 불일치");
            }
            rules(m,json.opt("dependencies"),true,abi);
            rules(m,json.opt("incompatibilities"),false,abi);
        }
        return m;
    }
    static void resolve(List<Mod> mods){
        Map<String,Mod> byId=new HashMap<>();Set<String> duplicates=new HashSet<>();
        for(Mod m:mods)if(m.error.isEmpty()&&byId.put(m.id,m)!=null)duplicates.add(m.id);
        for(Mod m:mods){
            if(duplicates.contains(m.id))m.notes.add("동일 ID 중복");
            for(boolean dep:new boolean[]{true,false}){
                for(Map.Entry<String,String> spec:(dep?m.requires:m.conflicts).entrySet()){
                    String id=spec.getKey(),rule=spec.getValue();Mod other=byId.get(id);
                    if(duplicates.contains(id)){m.notes.add(id+" 중복");continue;}
                    if(other==null){if(dep)m.notes.add("선택한 파일에 없음 · "+id+" "+rule);continue;}
                    try{if(dep!=matches(other.version,rule))m.issues.add((dep?"필수 버전 불일치 · ":"충돌 · ")+id+" "+rule);}
                    catch(Exception e){m.notes.add(id+" 버전 확인 필요");}
                }
            }
        }
    }

    static class Item {
        final String id,version,sha,name,gd,abi,sdk;
        Item(JSONObject v,String id,String gd,String abi)throws Exception{
            this.id=id;this.gd=gd;this.abi=abi;
            version=v.getString("version");sha=v.getString("hash");name=clean(v.getString("name"));sdk=v.getString("geode");
            require(id.equals(v.getString("mod_id"))&&id.length()<=128&&ID.matcher(id).matches()
                &&"accepted".equals(v.getString("status"))&&gd.equals(v.getJSONObject("gd").optString(abi))
                &&version.length()<64&&VERSION.matcher(version).matches()&&sha.matches("[0-9a-f]{64}")
                &&VERSION.matcher(sdk).matches()&&name.length()<=160,"Geode 배포 정보 확인 필요");
        }
    }
    static class Page {List<Item> items=new ArrayList<>();boolean more;}
    static String get(String url,OutputStream out,int limit)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(url).openConnection();
        c.setConnectTimeout(12000);c.setReadTimeout(20000);c.setInstanceFollowRedirects(false);
        c.setRequestProperty("User-Agent","Agate-Android/0.1.1");c.setRequestProperty("Accept-Encoding","identity");
        try{
            int code=c.getResponseCode();
            require(code==200,"Geode 응답 오류 ("+code+")");
            require(c.getContentLengthLong()<=limit,"파일이 너무 커요");
            try(InputStream in=c.getInputStream()){return copy(in,out,limit);}
        }finally{c.disconnect();}
    }
    static JSONObject payload(String url)throws Exception{
        ByteArrayOutputStream buf=new ByteArrayOutputStream();get(url,buf,4*MB);
        JSONObject data=new JSONObject(new String(buf.toByteArray(),UTF_8));
        require(data.optString("error","").isEmpty(),"Geode 검색 실패");
        return data.getJSONObject("payload");
    }
    static Page search(String query,String gd,String abi,int page)throws Exception{
        require(page>0&&page<=1000&&query.length()<=100,"검색 조건을 확인하세요");
        JSONObject data=payload(API+"?gd="+gd+"&platforms="+abi+"&per_page=20&page="+page+
            (query.isEmpty()?"":"&query="+URLEncoder.encode(query,"UTF-8")));
        JSONArray mods=data.getJSONArray("data");Page result=new Page();
        for(int i=0;i<mods.length();i++){
            JSONObject mod=mods.getJSONObject(i);String id=mod.getString("id");
            JSONArray versions=mod.getJSONArray("versions");
            for(int j=0;j<versions.length();j++){
                JSONObject v=versions.getJSONObject(j);
                if(!"accepted".equals(v.optString("status"))||v.optJSONObject("gd")==null||!gd.equals(v.getJSONObject("gd").optString(abi)))continue;
                try{result.items.add(new Item(v,id,gd,abi));break;}catch(IOException invalid){continue;}
            }
        }
        result.more=page*20<data.getInt("count");return result;
    }
    static Mod verify(Item item,File f,String digest)throws Exception{
        require(item.sha.equals(digest),"SHA-256 불일치 · 저장하지 않았어요");
        Mod mod=inspect(f,item.abi,digest);
        require(item.id.equals(mod.id)&&item.version.equals(mod.version)&&mod.binary&&
            (item.gd.equals(mod.gd)||"*".equals(mod.gd))&&item.sdk.replaceFirst("^v","").equals(mod.sdk),"배포 정보와 패키지가 달라요");
        return mod;
    }
    static Mod download(Item item,File f)throws Exception{
        String url=API+"/"+item.id+"/versions/"+item.version;
        JSONObject v=payload(url);
        Item current=new Item(v,item.id,item.gd,item.abi);
        require(current.version.equals(item.version)&&current.sha.equals(item.sha)&&(url+"/download").equals(v.getString("download_link")),"배포 정보가 바뀌었어요. 다시 검색하세요.");
        String digest;
        try(OutputStream out=new FileOutputStream(f)){
            digest=get("https://cdn.geode-sdk.org/mods/"+item.id+"/"+item.version+"/"+item.id+".geode",out,64*MB);
        }
        return verify(item,f,digest);
    }
}
