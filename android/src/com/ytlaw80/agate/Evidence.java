package com.ytlaw80.agate;

import java.io.*;
import java.util.*;
import java.util.regex.*;

/** Accept only structured Geode diagnostics. No line contents leave this parser. */
final class Evidence {
    static final String ID="[a-z0-9_-]{1,32}\\.[a-z0-9_-]{1,64}";
    static final String V="[0-9]{1,5}(?:\\.[0-9]{1,5}){1,3}(?:-(?:alpha|beta|rc)(?:\\.[0-9]{1,4})?)?";
    static final Pattern LOG=Pattern.compile("^[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\\.[0-9]{3})? +(INFO|ERROR) +(?:\\[[^\\]]{1,64}\\] +)?\\[Geode\\]: +");
    static final Pattern START=Pattern.compile("Running Geode v?("+V+") in Geometry Dash v?("+V+")(?: |$)");
    static final Pattern MOD=Pattern.compile("Loading mod ("+ID+") v?("+V+")");
    static final Pattern FAIL=Pattern.compile("(?:Failed to load binary for mod ("+ID+"):|("+ID+") failed to load(?::| for an unknown reason$))");
    static final Pattern LOADER=Pattern.compile("Loader Version: v?("+V+")");
    static final Pattern GD=Pattern.compile("(?:GD|Game) Version: v?("+V+")");
    static final Pattern FRAME=Pattern.compile("- ((?:lib)?"+ID+")(?:\\.android(?:32|64))?\\.(?:so|dll|dylib) \\+ 0x[0-9a-fA-F]+");
    static final Pattern HINT=Pattern.compile("Faulty Mod: (?:.*\\()?("+ID+")\\)?");
    static final Pattern ITEM=Pattern.compile("[xo!*~]? *\\| \\[v?("+V+")\\] ("+ID+")");

    static Map<String,String> parse(String text) throws IOException {
        Map<String,String> mods=new HashMap<>();
        Set<String> failed=new HashSet<>(),frames=new HashSet<>(),hints=new HashSet<>();
        String geode="",gd="unknown",section="",line;
        boolean crash=false;
        BufferedReader input=new BufferedReader(new StringReader(text));
        while((line=input.readLine())!=null){
            line=line.trim();
            if(line.length()>8192)return null;
            if(line.startsWith("== ")&&line.endsWith(" ==")){
                section=line;
                if(line.equals("== Geode Information ==")){
                    if(!geode.isEmpty()||crash)return null;
                    crash=true;
                }
                continue;
            }
            Matcher m;
            if(crash){
                if(section.equals("== Geode Information ==")){
                    if((m=LOADER.matcher(line)).matches())geode=m.group(1);
                    if((m=GD.matcher(line)).matches())gd=m.group(1);
                }else if(section.equals("== Exception Information ==")){
                    if((m=HINT.matcher(line)).matches())hints.add(m.group(1));
                }else if(section.startsWith("== Stack Trace")){
                    if((m=FRAME.matcher(line)).lookingAt())frames.add(m.group(1));
                }else if(section.equals("== Installed Mods ==")&&(m=ITEM.matcher(line)).matches()){
                    String old=mods.put(m.group(2),m.group(1));
                    if(old!=null&&!old.equals(m.group(1)))return null;
                }
                continue;
            }
            Matcher log=LOG.matcher(line);
            if(!log.lookingAt())continue;
            String msg=line.substring(log.end());
            if(log.group(1).equals("INFO")){
                if((m=START.matcher(msg)).lookingAt()){
                    if(!geode.isEmpty())return null;
                    geode=m.group(1);gd=m.group(2);
                }else if((m=MOD.matcher(msg)).matches()){
                    String old=mods.put(m.group(1),m.group(2));
                    if(old!=null&&!old.equals(m.group(2)))return null;
                }
            }else if((m=FAIL.matcher(msg)).lookingAt()){
                failed.add(m.group(1)==null?m.group(2):m.group(1));
            }
        }
        if(geode.isEmpty())return null;
        if(crash){
            for(String file:frames){
                String alt=file.startsWith("lib")?file.substring(3):"";
                if(mods.containsKey(file)==mods.containsKey(alt))return null;
                failed.add(mods.containsKey(file)?file:alt);
            }
            failed.remove("geode.loader");
            if(!hints.isEmpty()&&!hints.equals(failed))return null;
        }
        if(failed.size()!=1)return null;
        String id=failed.iterator().next();
        if(!mods.containsKey(id)||id.equals("geode.loader"))return null;
        Map<String,String> summary=new TreeMap<>();
        summary.put("mod",id);summary.put("version",mods.get(id));
        summary.put("geode",geode);summary.put("gd",gd);
        summary.put("platform","android");summary.put("evidence",crash?"frame":"load");
        return summary;
    }
}
