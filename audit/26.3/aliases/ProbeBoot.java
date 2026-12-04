import java.nio.file.Path;
import net.fabricmc.api.EnvType;
import net.fabricmc.loader.impl.launch.knot.Knot;

/** Code-level experiment, not a game/server launch. Gives the method test real transformed MC types. */
public class ProbeBoot {
    public static void main(String[] args) throws Exception {
        var knot = new Knot(EnvType.SERVER);
        var target = knot.init(new String[]{"nogui"});
        knot.addToClassPath(Path.of(args[0]));
        Class.forName(args[1], true, target).getMethod("run").invoke(null);
    }
}
