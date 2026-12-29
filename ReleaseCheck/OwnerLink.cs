using Mono.Cecil; using Mono.Cecil.Cil; internal sealed class BackupTransplant {
    private readonly ModuleDefinition target;
    private readonly Dictionary<string, TypeDefinition> types = new();
    private readonly Dictionary<string, MethodDefinition> methods = new();

    private BackupTransplant(ModuleDefinition target) => this.target = target;



    // Restricted to the verified December LWC module and the Scrufboy contract.
    internal static void Apply(ModuleDefinition installed, string changesPath)
    {
        using var source = ModuleDefinition.ReadModule(changesPath);
        if(installed.Assembly.Name.Name != "WindowsGSM" || source.Assembly.Name.Name != "ScrufboyChanges")
            throw new InvalidDataException("Unexpected project identity");
        var patch = new BackupTransplant(installed);
        var host = installed.GetType("WindowsGSM.MainWindow");
        if(!host.Fields.Any(f => f.Name == "MahAppSwitch_LwcTheme") ||
           !host.Methods.Any(m => m.Name == "ReportValheimMaintenanceResult") ||
           host.Fields.Any(f => f.Name == "scrufUi")) throw new InvalidDataException("Not the original Scrufboy host");
        var windows = source.GetType("WindowsGSM.MainWindow");
        var jobs = source.GetType("WindowsGSM.Functions.CrontabManager");
        var logic = source.GetType("WindowsGSM.ScrufboyRules");
        var cap=source.GetType("WindowsGSM.ScrufboyCapacity");
        patch.DeclareType(cap,null);
        patch.DeclareType(logic,null);
        var roots = new List<TypeDefinition> {logic,cap};
        foreach (var owner in new[] {windows,jobs})
            foreach(var t in owner.NestedTypes.Where(t=>t.Name!="ServerMetadata" && t.Name!="ServerStatus"))
            {
                roots.Add(t);
                patch.DeclareType(t,installed.GetType(owner.FullName));
            }
        var added=roots.SelectMany(AllTypes).ToList();
        var ui=windows.Fields.Single(f=>f.Name=="scrufUi");
        host.Fields.Add(new FieldDefinition(ui.Name,ui.Attributes,patch.Type(ui.FieldType)));
        var edits=new List<(MethodDefinition source,MethodDefinition target)>();
        foreach(var s in windows.Methods.Where(m => m.Name.StartsWith("Scruf",StringComparison.Ordinal)))
        {
            if(host.Methods.Any(m=>m.Name==s.Name)) throw new InvalidDataException("Member already exists");
            var helper=new MethodDefinition(s.Name,s.Attributes,patch.Type(s.ReturnType));
            foreach(var p in s.Parameters) helper.Parameters.Add(new ParameterDefinition(p.Name,p.Attributes,patch.Type(p.ParameterType)));
            host.Methods.Add(helper);
            edits.Add((s,helper));
        }
        void Integrate(TypeDefinition contract,string name, bool keep=true)
        {
            var src=contract.Methods.Single(m=>m.Name==name);
            var owner=installed.GetType(contract.FullName);
            var current=owner.Methods.Single(m=>m.FullName==src.FullName);
            if (current.IsStatic || current.HasGenericParameters || !current.HasBody)
                throw new InvalidDataException("Incompatible member "+name);
            // Preserve the installed implementation unchanged behind the new entry point.
            if(keep)
            {
                var previous=new MethodDefinition("Prior_"+name,MethodAttributes.Private|MethodAttributes.HideBySig,current.ReturnType);
                foreach(var p in current.Parameters) previous.Parameters.Add(new ParameterDefinition(p.Name,p.Attributes,p.ParameterType));
                previous.Body=current.Body;
                owner.Methods.Add(previous);
                if(!contract.Methods.Any(m=>m.FullName==previous.FullName)) throw new InvalidDataException("Missing original contract "+name);
                foreach(var a in current.CustomAttributes.Where(a=>a.AttributeType.Name=="AsyncStateMachineAttribute").ToArray())
                { previous.CustomAttributes.Add(a); current.CustomAttributes.Remove(a); }
            }
            edits.Add((src,current));
        }
        Integrate(windows,"OnClosing");
        Integrate(windows,"InitializeBackupOnStop");
        Integrate(windows,"NotifyIcon_MouseClick",false);
        Integrate(windows,"Server_BeginStop");
        Integrate(windows,"Refresh_EditConfig_Data");
        Integrate(windows,"Button_EditConfig_Save_Click");
        Integrate(jobs,"MainLoop");
        foreach(var t in added) patch.DeclareMembers(t);
        foreach(var t in added) patch.PopulateMembers(t);
        foreach(var pair in edits)
        {
            patch.CopyBody(pair.source,pair.target);
            foreach(var a in pair.source.CustomAttributes.Where(a=>a.AttributeType.Name=="AsyncStateMachineAttribute"))
            {
                var c=new CustomAttribute(patch.Method(a.Constructor));
                foreach(var a1 in a.ConstructorArguments)c.ConstructorArguments.Add(patch.AttributeArgument(a1));
                pair.target.CustomAttributes.Add(c);
            }
        }
        Console.WriteLine("Matched all seven owner entry points and three helper methods.");
    }

private static IEnumerable<TypeDefinition> AllTypes(TypeDefinition root)
    {
        yield return root;
        foreach (var type in root.NestedTypes.SelectMany(AllTypes))
            yield return type;
    }

    private void DeclareType(TypeDefinition source, TypeDefinition owner)
    {
        if (source.HasGenericParameters || target.GetType(source.FullName) != null)
            throw new InvalidOperationException("Unexpected type collision or generic type: " + source.FullName);
        var copy = new TypeDefinition(source.Namespace, source.Name, source.Attributes);
        if (owner == null) target.Types.Add(copy);
        else owner.NestedTypes.Add(copy);
        types.Add(source.FullName, copy);
        foreach (var nested in source.NestedTypes) DeclareType(nested, copy);
    }

    private void DeclareMembers(TypeDefinition source)
    {
        var owner = types[source.FullName];
        owner.BaseType = Type(source.BaseType);
        foreach (var contract in source.Interfaces) owner.Interfaces.Add(new InterfaceImplementation(Type(contract.InterfaceType)));
        foreach (var field in source.Fields)
        {
            var copy = new FieldDefinition(field.Name, field.Attributes, Type(field.FieldType));
            if (field.HasConstant) copy.Constant = field.Constant;
            if (field.InitialValue is { Length: > 0 }) copy.InitialValue = field.InitialValue;
            owner.Fields.Add(copy);
        }
        foreach (var method in source.Methods)
        {
            if (method.HasGenericParameters) throw new InvalidOperationException("Unexpected generic method " + method.FullName);
            var copy = new MethodDefinition(method.Name, method.Attributes, Type(method.ReturnType)) { ImplAttributes = method.ImplAttributes };
            foreach (var parameter in method.Parameters)
            {
                var newParameter = new ParameterDefinition(parameter.Name, parameter.Attributes, Type(parameter.ParameterType));
                if (parameter.HasConstant) newParameter.Constant = parameter.Constant;
                copy.Parameters.Add(newParameter);
            }
            owner.Methods.Add(copy);
            methods.Add(method.FullName, copy);
        }
    }

    private void PopulateMembers(TypeDefinition source)
    {
        var owner = types[source.FullName];
        CopyAttributes(source, owner);
        foreach (var field in source.Fields) CopyAttributes(field, owner.Fields.Single(copy => copy.Name == field.Name));
        foreach (var method in source.Methods)
        {
            var copy = methods[method.FullName];
            CopyAttributes(method, copy);
            CopyAttributes(method.MethodReturnType, copy.MethodReturnType);
            foreach (var parameter in method.Parameters) CopyAttributes(parameter, copy.Parameters[parameter.Index]);
            foreach (var contract in method.Overrides) copy.Overrides.Add(Method(contract));
            if (method.HasBody) CopyBody(method, copy);
        }
        foreach (var property in source.Properties)
        {
            var copy = new PropertyDefinition(property.Name, property.Attributes, Type(property.PropertyType))
            {
                GetMethod = property.GetMethod == null ? null : methods[property.GetMethod.FullName],
                SetMethod = property.SetMethod == null ? null : methods[property.SetMethod.FullName]
            };
            CopyAttributes(property, copy);
            owner.Properties.Add(copy);
        }
    }

    private void CopyAttributes(ICustomAttributeProvider source, ICustomAttributeProvider copy)
    {
        foreach (var attribute in source.CustomAttributes)
        {
            var replacement = new CustomAttribute(Method(attribute.Constructor));
            foreach (var parameter in attribute.ConstructorArguments) replacement.ConstructorArguments.Add(AttributeArgument(parameter));
            foreach (var field in attribute.Fields)
                replacement.Fields.Add(new CustomAttributeNamedArgument(field.Name, AttributeArgument(field.Argument)));
            foreach (var property in attribute.Properties)
                replacement.Properties.Add(new CustomAttributeNamedArgument(property.Name, AttributeArgument(property.Argument)));
            copy.CustomAttributes.Add(replacement);
        }
    }

    private CustomAttributeArgument AttributeArgument(CustomAttributeArgument argument) => new(Type(argument.Type),
        argument.Value switch
        {
            TypeReference value => Type(value),
            CustomAttributeArgument[] values => values.Select(AttributeArgument).ToArray(),
            _ => argument.Value
        });

    private TypeReference Type(TypeReference source)
    {
        if (source is GenericInstanceType generic)
        {
            var result = new GenericInstanceType(Type(generic.ElementType));
            foreach (var argument in generic.GenericArguments) result.GenericArguments.Add(Type(argument));
            return result;
        }
        if (source is ByReferenceType reference) return new ByReferenceType(Type(reference.ElementType));
        if (source is ArrayType array) return new ArrayType(Type(array.ElementType), array.Rank);
        if (source is RequiredModifierType modifier) return new RequiredModifierType(Type(modifier.ModifierType), Type(modifier.ElementType));
        if (types.TryGetValue(source.FullName, out var mapped)) return mapped;
        return target.GetType(source.FullName) is TypeDefinition local ? local : target.ImportReference(source);
    }

    private MethodReference Method(MethodReference source)
    {
        if (source is GenericInstanceMethod generic)
        {
            var result = new GenericInstanceMethod(Method(generic.ElementMethod));
            foreach (var argument in generic.GenericArguments) result.GenericArguments.Add(Type(argument));
            return result;
        }
        if (methods.TryGetValue(source.FullName, out var mapped)) return mapped;
        if (Type(source.DeclaringType) is TypeDefinition local && local.Module == target)
            return local.Methods.SingleOrDefault(method => method.FullName == source.FullName) ??
                throw new InvalidOperationException("Missing installed method " + source.FullName);
        var imported = target.ImportReference(source);
        if (source.DeclaringType is GenericInstanceType)
            imported.DeclaringType = Type(source.DeclaringType);
        return imported;
    }

    private FieldReference Field(FieldReference source) =>
        Type(source.DeclaringType) is TypeDefinition local && local.Module == target
            ? local.Fields.Single(field => field.Name == source.Name && field.FieldType.FullName == source.FieldType.FullName)
            : target.ImportReference(source);

private void CopyBody(MethodDefinition source, MethodDefinition destination) {
        var body = new MethodBody(destination) { InitLocals = source.Body.InitLocals, MaxStackSize = source.Body.MaxStackSize };
        destination.Body = body;
        foreach (var variable in source.Body.Variables) body.Variables.Add(new VariableDefinition(Type(variable.VariableType)));
        var instructions = new Dictionary<Instruction, Instruction>();
        foreach (var original in source.Body.Instructions)
        {
            var instruction = Instruction.Create(OpCodes.Nop);
            instruction.OpCode = original.OpCode;
            instructions.Add(original, instruction);
            body.Instructions.Add(instruction);
        }
        Instruction At(Instruction instruction) => instruction == null ? null : instructions[instruction];
        foreach (var (original, instruction) in instructions)
        {
            instruction.Operand = original.Operand switch
            {
                FieldReference field => Field(field),
                MethodReference method => Method(method),
                TypeReference type => Type(type),
                Instruction next => At(next),
                Instruction[] targets => targets.Select(At).ToArray(),
                ParameterDefinition parameter => parameter.Index < 0 ? body.ThisParameter : destination.Parameters[parameter.Index],
                VariableDefinition variable => body.Variables[variable.Index],
                _ => original.Operand
            };
        }
        foreach (var handler in source.Body.ExceptionHandlers)
            body.ExceptionHandlers.Add(new ExceptionHandler(handler.HandlerType)
            {
                TryStart = At(handler.TryStart), TryEnd = At(handler.TryEnd), HandlerStart = At(handler.HandlerStart),
                HandlerEnd = At(handler.HandlerEnd), FilterStart = At(handler.FilterStart),
                CatchType = handler.CatchType == null ? null : Type(handler.CatchType)
            });
    }
}
