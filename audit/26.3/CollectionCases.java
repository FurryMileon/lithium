import net.caffeinemc.mods.lithium.common.util.collections.*;
import java.util.*;
import java.util.function.Supplier;

// Standalone Java; no Minecraft, Fabric, auxiliary mods or Mixin bootstrap.
public class CollectionCases {
    static int mismatches;
    static void check(String name, String expected, Supplier<String> caseBody) {
        String result;
        try { result = caseBody.get(); } catch (RuntimeException e) { result = e.getClass().getSimpleName(); }
        if (!expected.equals(result)) mismatches++;
        System.out.printf("%s\t%s\t%s\t%s%n", name, expected.equals(result)?"PASS":"FAIL", expected, result);
    }
    static String iteratorCase(List<String> l, boolean direct) {
        l.add("A"); l.add("B"); l.add("C");
        Iterator<String> it=l.iterator(); String a=direct?it.next():(it.hasNext()?it.next():"-"); String b=it.next();
        return a+b+it.next()+":"+it.hasNext();
    }
    static String end(List<String> l) { l.add("A"); var it=l.iterator(); if(it.hasNext())it.next();return it.next(); }
    public static void main(String[] args) {
        check("masked.direct", "ABC:false", ()->iteratorCase(new MaskedList<>(),true));
        check("masked.optionalHasNext", "ABC:false", ()->iteratorCase(new MaskedList<>(),false));
        check("identityMask.direct", "ABC:false", ()->iteratorCase(new ReferenceMaskedList<>(),true));
        check("identityMask.end", "NoSuchElementException", ()->end(new ReferenceMaskedList<>()));
        check("identityMask.getFirstVisible", "ABC", ()->{var l=new ReferenceMaskedList<String>(); l.add("A");l.add("B");l.add("C");return l.get(0)+l.get(1)+l.get(2);});
        check("identityMask.afterRejectedDuplicate", "0", ()->{var l=new ReferenceMaskedList<String>();l.add("A");try{l.add("A");}catch(IllegalStateException expected){}l.setVisible("A",false);return ""+l.size();});
        check("identityMask.churn", "1", ()->{var l=new ReferenceMaskedList<Object>();l.add(new Object());for(int i=0;i<1000;i++){var x=new Object();l.add(x);l.remove(x);}return ""+l.totalSize();});
        check("hashed.iteratorSet", "1:B:false:true", ()->{var l=new HashedReferenceList<>(List.of("A"));var it=l.listIterator();it.next();it.set("B");return l.size()+":"+(l.isEmpty()?"-":l.get(0))+":"+l.contains("A")+":"+l.contains("B");});
        check("hashed.previousRemove", "[B]:false:true", ()->{var l=new HashedReferenceList<>(List.of("A","B"));var it=l.listIterator(1);it.previous();it.remove();return Arrays.toString(l.toArray())+":"+l.contains("A")+":"+l.contains("B");});
        check("hashed.sublistClear", "false", ()->{var l=new HashedReferenceList<>(List.of("A","B"));l.subList(0,1).clear();return ""+l.contains("A");});
        check("hashed.invalidAdd", "false", ()->{var l=new HashedReferenceList<>(List.of("A"));try{l.add(9,"B");}catch(IndexOutOfBoundsException expected){}return ""+l.contains("B");});
        check("hashed.nullRemoval", "false", ()->{var l=new HashedReferenceList<>(Collections.singletonList(null));l.remove(0);return ""+l.contains(null);});
        check("bucket.exhausted", "NoSuchElementException", ()->{var l=new BucketedList<String>(2);l.addToBucket(0,"A");var it=l.iterator();it.next();return it.next();});
        System.out.println("differences="+mismatches); if(args.length!=0&&mismatches!=Integer.parseInt(args[0]))System.exit(1);
    }
}
